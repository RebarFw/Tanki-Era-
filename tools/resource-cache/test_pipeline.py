import copy,hashlib,json,pathlib,struct,tempfile,unittest,subprocess,sys
from publish import canonical,validate_cache
from refresh import refresh,activate,snapshot,atomic

def bundle(root,name,resources):
    rows=[];payload=bytearray()
    for key,files in resources.items():
        for filename,data in files.items():
            rows.append(dict(path=key.replace(':','/')+'/'+filename,sha256=hashlib.sha256(data).hexdigest(),size=len(data),offset=len(payload)));payload.extend(data)
    header=canonical(dict(format=1,files=rows));binary=b'TEPK\x01'+struct.pack('>I',len(header))+header+payload
    digest=hashlib.sha256(binary).hexdigest();path='packages/'+digest+'.tpk';atomic(root/path,binary)
    return dict(group='core',path=path,resources=list(resources),sha256=digest,size=len(binary),version=digest,
        url='https://github.com/RebarFw/Tanki-Era-/releases/download/resource-cache-v1/'+digest+'.tpk')

class Pipeline(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.home=pathlib.Path(self.temp.name);self.cache=self.home/'cache';self.static=self.home/'static';self.cache.mkdir()
        self.parts={'one':{'1:1':{'image.png':b'first'}},'two':{'2:1':{'image.png':b'second'}}}
        resources={};packages={}
        for name,content in self.parts.items():
            packages[name]=bundle(self.cache,name,content)
            for key,files in content.items():
                metadata={}
                for filename,data in files.items():
                    path=key.replace(':','/')+'/'+filename;atomic(self.static/path,data)
                    metadata[filename]=dict(path=path,sha256=hashlib.sha256(data).hexdigest(),size=len(data))
                resource_id,version=map(int,key.split(':'));resources[key]=dict(id=resource_id,version=version,package=name,files=metadata,scope='common',type=10,revision='original')
        self.manifest=dict(format=1,cacheVersionBump=854977,common=list(resources),maps={'map':dict(resources=list(resources))},resources=resources,packages=packages,version='initial')
        self.write(self.manifest);old=(self.cache/'manifest.json').read_bytes();self.old_sha=snapshot(self.cache,old);atomic(self.cache/'active-release.sha256',(self.old_sha+'\n').encode())
    def tearDown(self):self.temp.cleanup()
    def write(self,m):
        data=canonical(m);atomic(self.cache/'manifest.json',data);atomic(self.cache/'manifest.sha256',(hashlib.sha256(data).hexdigest()+'\n').encode())
    def test_compact_garage_reuses_exact_ranges_and_preserves_resources(self):
        import random
        # A loose file can precede its archive in the index. A nearly identical
        # file must still have its own range, regardless of its filename.
        image = random.Random(12).randbytes(96 * 1024)
        other = b'!' + image[1:]
        archive = struct.pack('>IH', 1, 1) + b'i' + struct.pack('>I', len(image)) + image
        files = {'details.jpg': image, '3ds.tara': archive, 'copy.jpg': image,
                 'different.jpg': other, 'more.tara': archive}
        package = bundle(self.cache, 'one', {'1:1': files})
        package.update(group='garage', zlib={'size': 1})
        self.manifest['packages']['one'] = package
        self.manifest['resources']['1:1']['files'] = {
            name: dict(path='1/1/' + name, size=len(data), sha256=hashlib.sha256(data).hexdigest())
            for name, data in files.items()
        }
        self.write(self.manifest)
        self.assertEqual(refresh(self.cache, None), ['one'])
        result, _ = validate_cache(self.cache)
        compact = result['packages']['one']
        self.assertNotIn('url', compact)
        self.assertNotIn('zlib', compact)
        self.assertEqual(result['resources'], self.manifest['resources'])
        self.assertEqual(result['packages']['two'], self.manifest['packages']['two'])
        self.assertEqual((self.cache/'active-release.sha256').read_text().strip(), self.old_sha)
        self.assertTrue((self.cache/package['path']).exists())
        binary = (self.cache/compact['path']).read_bytes()
        start = 9 + struct.unpack('>I', binary[5:9])[0]
        self.assertEqual(len(binary) - start, len(archive) + len(other))
        for row in json.loads(binary[9:start])['files']:
            pos = start + row['offset']
            self.assertEqual(binary[pos:pos + row['size']], files[row['path'].split('/')[-1]])
        self.assertEqual(refresh(self.cache, None), [])
        self.assertEqual(validate_cache(self.cache)[0], result)
        # A later edit to a loose file must not mutate bytes in the archive.
        atomic(self.static/'1/1/details.jpg', b'new')
        self.assertEqual(refresh(self.cache, self.static), ['one'])
        edited, _ = validate_cache(self.cache)
        self.assertEqual(edited['resources']['1:1']['files']['3ds.tara']['sha256'],
                         hashlib.sha256(archive).hexdigest())
        self.assertEqual(refresh(self.cache, None), [])

    def test_garage_keeps_already_compressible_package(self):
        from refresh import encode_bundle, compact_bundle
        data = b'a' * 100000
        files = {'one.jpg': data, 'two.jpg': data}
        original = encode_bundle(files)
        self.assertGreater(len(original) - len(encode_bundle(files, True)), 32768)
        self.assertEqual(compact_bundle(files, original), original)

    def test_garage_compaction_checks_input_before_repacking(self):
        self.manifest['packages']['one']['group'] = 'garage'
        self.write(self.manifest)
        before = (self.cache/'manifest.json').read_bytes()
        atomic(self.cache/self.manifest['packages']['one']['path'], b'corrupt')
        with self.assertRaises(AssertionError):
            refresh(self.cache, None)
        self.assertEqual((self.cache/'manifest.json').read_bytes(), before)

    def test_identical_resources_share_a_download_but_keep_their_ids(self):
        from compact_cache import compact
        from publish import prepare_variants
        original = b'unchanged image' * 8192
        for name, key in [('one', '1:1'), ('two', '2:1')]:
            package = bundle(self.cache, name, {key: {'image.png': original}})
            self.manifest['packages'][name] = package
            f = self.manifest['resources'][key]['files']['image.png']
            atomic(self.static/f['path'], original)
            f.update(size=len(original), sha256=hashlib.sha256(original).hexdigest())
        self.write(self.manifest)
        self.assertGreater(compact(self.cache), 0)
        result, coverage = validate_cache(self.cache)
        self.assertEqual(coverage['packages'], 1)
        self.assertEqual(coverage['verified_file_records'], 2)
        self.assertEqual(result['maps'], self.manifest['maps'])
        for key, entry in result['resources'].items():
            self.assertEqual(entry, dict(self.manifest['resources'][key], package='one'))
        self.assertEqual((self.cache/'active-release.sha256').read_text().strip(), self.old_sha)
        self.assertEqual(compact(self.cache), 0)
        self.assertEqual(refresh(self.cache, self.static), [])
        package = result['packages']['one']
        variants = prepare_variants(self.cache, result, self.home, {})
        digest, path = variants[package['sha256']]
        self.assertEqual(digest, package['zlib']['sha256'])
        path.write_bytes(b'bad')
        with self.assertRaises(ValueError):
            prepare_variants(self.cache, result, self.home, {})
        # Editing the second resource must leave the first one intact.
        atomic(self.static/'2/1/image.png', b'edited')
        self.assertEqual(refresh(self.cache, self.static), ['one'])
        updated, _ = validate_cache(self.cache)
        self.assertEqual(updated['resources']['1:1'], result['resources']['1:1'])
        self.assertNotIn('zlib', updated['packages']['one'])

    def test_large_target_or_extra_preload_fails_before_switch(self):
        from compact_cache import check_layout
        candidate = copy.deepcopy(self.manifest)
        candidate['packages']['one']['size'] += 1
        with self.assertRaisesRegex(ValueError, 'single-resource'):
            check_layout(self.manifest, candidate)
        candidate = copy.deepcopy(self.manifest)
        candidate['resources']['1:1']['revision'] = 'another revision'
        with self.assertRaisesRegex(ValueError, 'metadata'):
            check_layout(self.manifest, candidate)
        candidate = copy.deepcopy(self.manifest)
        candidate['maps']['map']['resources'].reverse()
        with self.assertRaisesRegex(ValueError, 'contract'):
            check_layout(self.manifest, candidate)

    def test_shared_preload_cannot_split_into_more_downloads(self):
        from compact_cache import check_layout
        before = copy.deepcopy(self.manifest)
        before['resources']['2:1']['package'] = 'one'
        before['packages']['one']['size'] = 99999
        with self.assertRaisesRegex(ValueError, 'Heavier preload'):
            check_layout(before, self.manifest)

    def test_optional_battle_copy_moves_into_common_only(self):
        from compact_cache import destinations
        shared = copy.deepcopy(self.manifest)
        resource = shared['resources']['1:1']
        resource.update(scope='optional', files=copy.deepcopy(shared['resources']['2:1']['files']))
        shared['packages']['one'].update(group='battle', size=1)
        self.assertEqual(destinations(shared), {'1:1': 'two'})
        shared['resources']['2:1']['scope'] = 'optional'
        shared['packages']['two']['size'] = 1
        shared['packages']['one']['size'] = 2
        self.assertEqual(destinations(shared), {})
        shared['resources']['2:1']['scope'] = 'common'
        # The same bytes under a different logical filename are not a match.
        resource['files']['other.png'] = resource['files'].pop('image.png')
        self.assertEqual(destinations(shared), {})

    def test_historical_package_entries_are_not_migrated(self):
        from compact_cache import destinations
        shared = copy.deepcopy(self.manifest)
        shared['resources']['2:1']['files'] = copy.deepcopy(shared['resources']['1:1']['files'])
        self.assertTrue(destinations(shared))
        shared['packages']['two']['resources'].append('1:1')
        self.assertEqual(destinations(shared), {})

    def test_non_garage_refresh_shares_identical_bytes(self):
        import random
        data = random.Random(29).randbytes(96 * 1024)
        for name in ('image.png', 'another.png'):
            atomic(self.static/'1/1'/name, data)
        self.assertEqual(refresh(self.cache, self.static), ['one'])
        result, coverage = validate_cache(self.cache)
        self.assertEqual(coverage['verified_file_records'], 3)
        self.assertLess(result['packages']['one']['size'], len(data) + 1024)
        self.assertEqual(refresh(self.cache, self.static), [])

    def test_snapshot_reuse_requires_the_matching_github_asset(self):
        from publish import prepare_variants
        package = self.manifest['packages']['one']
        digest = 'a' * 64
        name = digest + '.tpk.zlib'
        url = package['url'].rsplit('/', 1)[0] + '/' + name
        package['zlib'] = dict(size=20, sha256=digest, url=url)
        self.write(self.manifest)
        generation = snapshot(self.cache, (self.cache/'manifest.json').read_bytes())
        atomic(self.cache/'active-release.sha256', generation.encode())
        asset = dict(size=20, name=name, browser_download_url=url)
        result = prepare_variants(self.cache, self.manifest, self.home, {digest: asset})
        self.assertEqual(result[package['sha256']], (digest, None))
        asset['size'] += 1
        self.assertEqual(prepare_variants(self.cache, self.manifest, self.home, {}), {})
        self.assertEqual(prepare_variants(self.cache, self.manifest, self.home, {digest: asset}), {})

    def test_wrong_variant_cannot_be_published(self):
        import zlib
        from publish import compressed_bundle
        source = self.home/'packages/first.tpk'
        atomic(source, b'first' * 1000)
        body = zlib.compress(b'second' * 1000)
        digest = hashlib.sha256(body).hexdigest()
        atomic(self.home/'variants'/(digest + '.tpk.zlib'), body)
        with self.assertRaisesRegex(ValueError, 'does not match'):
            compressed_bundle(source, self.home, dict(sha256=digest, size=len(body)))

    def test_no_gain_preserves_the_original_manifest(self):
        from compact_cache import compact
        original = (self.cache/'manifest.json').read_bytes()
        self.assertEqual(compact(self.cache), 0)
        self.assertEqual((self.cache/'manifest.json').read_bytes(), original)
        atomic(self.cache/'manifest.sha256', b'broken')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            compact(self.cache)

    def test_complete_coverage(self):self.assertTrue(validate_cache(self.cache)[1]['all_required_resources_covered'])
    def test_unchanged_cache_reuses_every_bundle(self):
        before=copy.deepcopy(self.manifest['packages']);self.assertEqual(refresh(self.cache,self.static),[]);self.assertEqual(json.loads((self.cache/'manifest.json').read_bytes())['packages'],before)
    def test_one_edit_rebuilds_only_its_bucket(self):
        atomic(self.static/'1/1/image.png',b'changed')
        self.assertEqual(refresh(self.cache,self.static),['one']);m=json.loads((self.cache/'manifest.json').read_bytes())
        self.assertEqual(m['packages']['two'],self.manifest['packages']['two']);self.assertNotEqual(m['packages']['one']['sha256'],self.manifest['packages']['one']['sha256'])
        self.assertEqual(m['cacheVersionBump'],854977);validate_cache(self.cache)
    def test_new_texture_in_registered_resource_is_included(self):
        atomic(self.static/'1/1/extra.jpg',b'additional texture')
        self.assertEqual(refresh(self.cache,self.static),['one']);m=json.loads((self.cache/'manifest.json').read_bytes());self.assertIn('extra.jpg',m['resources']['1:1']['files']);validate_cache(self.cache)
    def test_unregistered_asset_is_not_invented_as_a_common_resource(self):
        atomic(self.static/'999/1/image.jpg',b'not registered');self.assertEqual(refresh(self.cache,self.static),[])
        self.assertNotIn('999:1',json.loads((self.cache/'manifest.json').read_bytes())['resources'])
    def test_corrupted_bundle_rejected(self):
        p=self.cache/self.manifest['packages']['one']['path'];p.write_bytes(b'corrupt')
        with self.assertRaises(AssertionError):validate_cache(self.cache)
    def test_missing_required_resource_rejected(self):
        m=copy.deepcopy(self.manifest);m['common'].append('999:1');self.write(m)
        with self.assertRaises(AssertionError):validate_cache(self.cache)
    def test_authoring_edit_cannot_change_active_generation(self):
        m=copy.deepcopy(self.manifest);m['version']='not yet uploaded';self.write(m)
        self.assertEqual((self.cache/'active-release.sha256').read_text().strip(),self.old_sha)
        self.assertEqual(json.loads((self.cache/('manifest-'+self.old_sha+'.json')).read_bytes())['version'],'initial')
    def test_activation_installs_content_before_pointer_and_preserves_rollback(self):
        candidate=self.home/'candidate';candidate.mkdir();m=copy.deepcopy(self.manifest);m['version']='published';data=canonical(m)
        atomic(candidate/'manifest.json',data);atomic(candidate/'manifest.sha256',(hashlib.sha256(data).hexdigest()+'\n').encode())
        url='https://github.com/RebarFw/Tanki-Era-/releases/download/resource-cache-v1/manifest-'+hashlib.sha256(data).hexdigest()+'.json'
        atomic(candidate/'publication.json',json.dumps(dict(manifest_download_url=url)).encode())
        runtime=self.home/'runtime';new_sha=activate(self.cache,runtime,candidate)
        for root in [self.cache,runtime]:
            self.assertEqual((root/'active-release.sha256').read_text().strip(),new_sha)
            self.assertEqual((root/('manifest-'+new_sha+'.json')).read_bytes(),data);validate_cache(root)
            redirects=dict(line.split('=',1)for line in (root/'github-downloads.properties').read_text().splitlines())
            self.assertEqual(redirects['manifest-'+new_sha+'.json'],url)
            for p in m['packages'].values():self.assertEqual(redirects[p['path']],p['url'])
        self.assertTrue((self.cache/('manifest-'+self.old_sha+'.json')).is_file())
    def test_immutable_snapshot_cannot_be_overwritten(self):
        path=self.cache/('manifest-'+self.old_sha+'.json');path.write_bytes(b'bad')
        with self.assertRaises(AssertionError):snapshot(self.cache,canonical(self.manifest))
    def test_explicit_noop_publication_runs_while_watcher_idle_and_preserves_pid(self):
        from auto_publish import exclusive,signature
        runtime=self.home/'server';home=runtime/'resource-publication';home.mkdir(parents=True)
        atomic(home/'enabled.json',b'{"enabled":true}')
        atomic(home/'publisher.pid',b'watcher-owner\n')
        atomic(home/'state.json',json.dumps(dict(signature=signature(runtime/'src/main/resources/data'))).encode())
        with exclusive(home/'watcher.lock')as locked:
            self.assertTrue(locked)
            result=subprocess.run([sys.executable,str(pathlib.Path(__file__).with_name('auto_publish.py')),'--runtime',str(runtime),'--once'],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('already published and active',result.stdout)
        self.assertEqual((home/'publisher.pid').read_bytes(),b'watcher-owner\n')

if __name__=='__main__':unittest.main()
