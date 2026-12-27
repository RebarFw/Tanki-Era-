package {
    import flash.desktop.NativeApplication;
    import flash.display.*;
    import flash.display3D.*;
    import flash.events.*;
    import flash.filesystem.*;
    import flash.geom.*;
    import flash.net.*;
    import flash.system.*;
    import flash.utils.*;
    import mx.core.BitmapAsset;

    public class TextureCheck extends Sprite {
        private static const gfx:Namespace = new Namespace("http://alternativaplatform.com/en/alternativagfx");
        private var library:Loader = new Loader();
        private var out:FileStream = new FileStream();
        private var gpu:Object, frames:Object, join:Object, Resource:Class;
        private var ctx:Context3D, shader:Program3D, quad:VertexBuffer3D, indices:IndexBuffer3D;
        private var names:Array = ["grass.jpg", "tile.jpg", "paint.png"];
        private var sources:Array = [];
        private var differences:int;

        public function TextureCheck() {
            new BitmapAsset();
            stage.frameRate = 60;
            stage.align = StageAlign.TOP_LEFT;
            stage.scaleMode = StageScaleMode.NO_SCALE;
            out.open(File.applicationStorageDirectory.resolvePath("check.log"), FileMode.WRITE);
            loaderInfo.uncaughtErrorEvents.addEventListener(UncaughtErrorEvent.UNCAUGHT_ERROR,
                function(e:UncaughtErrorEvent):void { fail(e.error); });
            log("AIR " + Capabilities.version);
            library.contentLoaderInfo.addEventListener(Event.COMPLETE, loaded);
            library.contentLoaderInfo.addEventListener(IOErrorEvent.IO_ERROR, fail);
            library.load(new URLRequest("app:/library.swf"),
                new LoaderContext(false, new ApplicationDomain(ApplicationDomain.currentDomain)));
        }

        private function log(s:String):void { out.writeUTFBytes(s + "\n"); }
        private function fail(error:*):void {
            log("FAIL " + error + (error is Error ? "\n" + error.getStackTrace() : ""));
            out.close();
            NativeApplication.nativeApplication.exit(1);
        }
        private function require(ok:Boolean, message:String):void { if (!ok) throw new Error(message); }
        private function loaded(e:Event):void {
            var domain:ApplicationDomain = library.contentLoaderInfo.applicationDomain;
            gpu = domain.getDefinition("BattleGpuCare");
            frames = domain.getDefinition("FrameCare");
            join = domain.getDefinition("BattleJoin");
            Resource = domain.getDefinition("alternativa.gfx.core.BitmapTextureResource") as Class;
            nextSource();
        }
        private function nextSource():void {
            if (sources.length == names.length) {
                var s:Stage3D = stage.stage3Ds[0];
                s.addEventListener(Event.CONTEXT3D_CREATE, ready);
                s.addEventListener(ErrorEvent.ERROR, fail);
                s.requestContext3D(Context3DRenderMode.AUTO);
                return;
            }
            var image:Loader = new Loader();
            image.contentLoaderInfo.addEventListener(IOErrorEvent.IO_ERROR, fail);
            image.contentLoaderInfo.addEventListener(Event.COMPLETE, function(e:Event):void {
                sources.push(Bitmap(image.content).bitmapData);
                nextSource();
            });
            image.load(new URLRequest("app:/" + names[sources.length]));
        }

        // Pass a fullscreen quad and UVs directly to a single sampler, mip level zero.
        private function program(fragment:Boolean):ByteArray {
            var b:ByteArray = new ByteArray();
            b.endian = Endian.LITTLE_ENDIAN;
            b.writeByte(0xa0); b.writeUnsignedInt(1); b.writeByte(0xa1); b.writeByte(fragment ? 1 : 0);
            function op(code:uint, dest:uint, src:uint, idx:uint):void {
                b.writeUnsignedInt(code);
                b.writeUnsignedInt(dest << 24 | 0x0f0000);
                b.writeUnsignedInt(0xe4000000 | idx);
                b.writeUnsignedInt(src);
                b.writeUnsignedInt(0);
                b.writeUnsignedInt(code == 0x28 ? 5 : 0);
            }
            if (fragment) {
                op(0x28, 2, 4, 0); // tex ft0, v0, fs0 <2d,nearest,clamp,mipnone>
                op(0, 3, 2, 0);    // mov oc, ft0
            } else {
                op(0, 3, 0, 0);    // mov op, va0
                op(0, 4, 0, 1);    // mov v0, va1
            }
            b.position = 0;
            return b;
        }
        private function ready(e:Event):void {
            ctx = stage.stage3Ds[0].context3D;
            log("Stage3D " + ctx.driverInfo);
            ctx.enableErrorChecking = true;
            ctx.configureBackBuffer(512, 512, 0, true);
            shader = ctx.createProgram();
            shader.upload(program(false), program(true));
            quad = ctx.createVertexBuffer(4,4);
            indices = ctx.createIndexBuffer(6);
            indices.uploadFromVector(Vector.<uint>([0,1,2,2,1,3]), 0, 6);
            compare();
        }
        private function texture(src:BitmapData):Object {
            var resource:Object = new Resource(src,true,false,false);
            resource.gfx::create(ctx);
            resource.gfx::upload();
            return resource;
        }
        private function render(r:Object, name:String):BitmapData {
            var u:Number = r.correctionU, v:Number = r.correctionV;
            quad.uploadFromVector(Vector.<Number>([-1,1,0,0, 1,1,u,0, -1,-1,0,v, 1,-1,u,v]),0,4);
            ctx.clear(0,0,0,1);
            ctx.setProgram(shader);
            ctx.setVertexBufferAt(0,quad,0,Context3DVertexBufferFormat.FLOAT_2);
            ctx.setVertexBufferAt(1,quad,2,Context3DVertexBufferFormat.FLOAT_2);
            ctx.setTextureAt(0,r.texture);
            ctx.drawTriangles(indices);
            var pixels:BitmapData = new BitmapData(512,512,false,0);
            ctx.drawToBitmapData(pixels);
            ctx.setTextureAt(0,null);
            ctx.present();
            var stream:FileStream = new FileStream();
            stream.open(File.applicationStorageDirectory.resolvePath(name + ".png"), FileMode.WRITE);
            var Options:Class = getDefinitionByName("flash.display.PNGEncoderOptions") as Class;
            stream.writeBytes(Object(pixels).encode(pixels.rect,new Options()));
            stream.close();
            require(pixels.getPixel(7,9) != pixels.getPixel(441,450), "Invalid render " + name);
            return pixels;
        }
        private function compare():void {
            for (var i:int = 0; i < names.length; ++i) {
                var src:BitmapData = sources[i];
                var label:String = names[i].split(".")[0];
                gpu.memory(800);
                var a:Object = texture(src);
                var reference:BitmapData = render(a,label + "-normal");
                a.dispose();
                for each (var mb:int in [1220,1290,1380]) {
                    gpu.memory(mb);
                    var b:Object = texture(src);
                    var shot:BitmapData = render(b,label + "-" + mb);
                    var diff:* = reference.compare(shot);
                    var equal:Boolean = diff === 0;
                    log(label + " " + src.width + "x" + src.height + " at " + mb + " MiB compact=" +
                        gpu.compact(b) + " identical=" + equal);
                    if (!equal || gpu.compact(b)) ++differences;
                    if (diff is BitmapData) diff.dispose();
                    shot.dispose();
                    b.dispose();
                }
                reference.dispose();
            }
            log(gpu.textureStats());
            exerciseFallback();
        }
        private var device:Object;
        private var slots:Array = [null,null];
        private var active:Object, cold:Object, bound:Object, rescued:Object, staged:Object;
        private var activeHandle:Object;
        private var expected:BitmapData;
        private var started:int;
        private var retrySeen:Boolean = false;
        private var restored:Boolean = false;
        private var stagedOK:Boolean = false;

        private function exerciseFallback():void {
            device = {stage:stage,stage3DIndex:0};
            gpu.memory(800);
            active = texture(sources[0]);
            activeHandle = active.texture;
            gpu.bind(device,slots,active);
            gpu.memory(1380);
            gpu.resume();
            log("Fresh unbound texture retained=" + (active.texture === activeHandle));
            require(active.texture === activeHandle, "Just-drawn resource evicted");
            require(!differences, "Unexpected downscales in the full-size path");

            // Supply a failing allocator without exhausting the host or losing the real
            // Stage3D context. Test the same create -> fault -> rescue path as the game.
            var attempts:int = 0;
            var noSpace:Object = {createTexture:function(w:int,h:int,fmt:String,rt:Boolean):Object {
                ++attempts;
                throw new Error("simulated allocation failure",3691);
            }};
            var rejected:Boolean = false;
            try { gpu.bitmap({},noSpace,1024,1024); }
            catch (e:Error) {
                if (e.errorID != 3691) throw e;
                gpu.fault(e,1024,1024);
                rejected = true;
            }
            require(rejected && attempts > 0, "Failure injection missed");
            rescued = texture(sources[2]);
            expected = render(rescued, "paint-before-fault");
            require(gpu.rescue(rescued,sources[2],1024,1024) === false, "Lost texture after recovery");
            require(gpu.compact(rescued), "No temporary fallback");
            var reduced:BitmapData = render(rescued, "paint-rescued");
            var diff:* = expected.compare(reduced);
            require(diff is BitmapData, "Recovery did not use a smaller upload");
            diff.dispose();
            reduced.dispose();
            slots[0] = rescued;
            gpu.bind(device,slots,rescued);

            // Recreate a tank paint while the short preview queue is active.
            frames.attach(stage);
            frames.paint(sources[2]);
            frames.initStart();
            staged = texture(sources[2]);
            frames.initDone();
            require(frames.pendingCount == 1, "Paint preview did not enter the queue");
            cold = texture(sources[1]);
            bound = texture(sources[1]);
            slots[1] = bound;
            gpu.bind(device,slots,bound);
            gpu.bind(device,slots,cold);
            started = getTimer();
            tick();
        }

        private function tick():void {
            var elapsed:int = getTimer() - started;
            gpu.bind(device,slots,active);
            gpu.memory(1380);
            gpu.resume();
            require(active.texture === activeHandle, "Active grass texture discarded");
            require(bound.texture && bound.context === ctx, "Bound texture discarded");
            if (!frames.pendingCount && !stagedOK) {
                var painted:BitmapData = render(staged,"paint-joined");
                require(expected.compare(painted) === 0, "Paint remained at thumbnail resolution");
                painted.dispose();
                log("Staged paint returned to full detail" + frames.sample());
                stagedOK = true;
            }
            if (!retrySeen) {
                require(gpu.compact(rescued) && rescued.texture, "Bound recovery texture discarded");
                if (elapsed >= 8500) {
                    slots[0] = null;
                    retrySeen = true;
                }
            } else if (!restored && !rescued.isCreated(ctx)) {
                rescued.gfx::create(ctx);
                rescued.gfx::upload();
                require(!gpu.compact(rescued), "Fallback still compact after cooldown");
                var pixels:BitmapData = render(rescued,"paint-restored");
                require(expected.compare(pixels) === 0, "Paint changed after recovery");
                pixels.dispose();
                restored = true;
                log("Full-size paint restored at 1380 MiB after unbinding " + elapsed + " ms");
            }
            if (elapsed < 14500) require(cold.texture && cold.context === ctx, "Early eviction");
            if (elapsed < 16000) { setTimeout(tick, 200); return; }
            require(!cold.texture && !cold.context, "Unused GPU upload retained");
            require(stagedOK && restored, "Recovery incomplete");
            cold.gfx::create(ctx);
            cold.gfx::upload();
            require(!gpu.compact(cold), "Cold texture reloaded at reduced size");
            log("Active and bound textures retained. Idle texture reclaimed and rebuilt." + gpu.textureStats());
            finish();
        }

        private function finish():void {
            require(!differences, differences + " resolution regressions");
            log("PASS");
            out.close();
            NativeApplication.nativeApplication.exit();
        }
    }
}
