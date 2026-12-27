import com.jpexs.decompiler.flash.SWF;
import com.jpexs.decompiler.flash.SWFCompression;
import com.jpexs.decompiler.flash.abc.ABC;
import com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instruction;
import com.jpexs.decompiler.flash.abc.types.traits.TraitMethodGetterSetter;
import com.jpexs.decompiler.flash.tags.Tag;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;
import static com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instructions.*;

/** Let a portable launcher redirect DiskCache. Older launchers keep their original root. */
public final class PatchCacheRoot {
    private static final String DISK_CACHE = "tanki.cache.DiskCache";
    private static final String PROVIDER = "era.launcher.PortableCache";

    private static AVM2Instruction op(int code, int... args) {
        return new AVM2Instruction(0, code, args);
    }

    private static ABC cache(SWF swf) {
        return swf.getAbcList().stream().map(t -> t.getABC())
            .filter(a -> a.findClassByName(DISK_CACHE) >= 0).findFirst().orElseThrow();
    }

    private static int markGameCache(ABC abc) throws Exception {
        var pool = abc.constants;
        var manager = abc.instance_info.get(abc.findClassByName("tanki.cache.ResourceManager"));
        for (var trait : manager.instance_traits.traits) {
            if (!(trait instanceof TraitMethodGetterSetter m) ||
                !"configure".equals(pool.getString(pool.getMultiname(m.name_index).name_index))) continue;
            var body = abc.findBody(m.method_info);
            var code = body.getCode();
            var ctor = code.adr2ins(164);
            if (ctor.definition.instructionCode != ConstructProp || ctor.operands[1] != 1 ||
                !"DiskCache".equals(pool.getString(pool.getMultiname(ctor.operands[0]).name_index)))
                throw new IllegalStateException("Unexpected ResourceManager.configure");
            // Both the garage and game use 64-character hashes. Mark only game roots.
            // Legacy DiskCache truncates the key to 32 chars, so its path is unchanged.
            body.insertAll(code.adr2pos(164), List.of(
                op(PushString, pool.getStringId(":resources", true)), op(Add)));
            body.max_stack++;
            body.markOffsets();
            code.checkValidOffsets(body);
            body.setModified();
            return m.method_info;
        }
        throw new IllegalStateException("Missing ResourceManager.configure");
    }

    private static void patch(ABC abc) throws Exception {
        var pool = abc.constants;
        var body = abc.findBody(abc.instance_info.get(abc.findClassByName(DISK_CACHE)).iinit_index);
        var code = body.getCode();
        var store = code.adr2ins(105);
        if (store.definition.instructionCode != InitProperty ||
            !"root".equals(pool.getString(pool.getMultiname(store.operands[0]).name_index)) ||
            code.adr2ins(89).definition.instructionCode != PushString ||
            !"AppData/Local/TankiEra/cache/".equals(pool.getString(code.adr2ins(89).operands[0])))
            throw new IllegalStateException("Expected original DiskCache constructor");

        int domain = pool.getQnameId("ApplicationDomain", 22, "flash.system", true);
        int current = pool.getPublicQnameId("currentDomain", true);
        int key = pool.getStringId(PROVIDER, true);
        // Stack at entry is [this, legacyRoot]. Compatible launchers supply the class in their
        // parent domain. Look it up dynamically to keep the shared library compatible.
        var redirect = List.of(op(GetLex, domain), op(GetProperty, current), op(PushString, key),
            op(CallProperty, pool.getPublicQnameId("getDefinition", true), 1),
            op(Swap), op(GetLocal1), op(CallProperty, pool.getPublicQnameId("resourceRoot", true), 2));
        int skip = redirect.stream().mapToInt(AVM2Instruction::getBytesLength).sum();
        var block = new java.util.ArrayList<>(List.of(op(GetLex, domain), op(GetProperty, current),
            op(PushString, key), op(CallProperty, pool.getPublicQnameId("hasDefinition", true), 1),
            op(IfFalse, 0)));
        block.addAll(redirect);
        body.insertAll(code.adr2pos(105), block);
        body.max_stack = Math.max(body.max_stack, 4);
        body.markOffsets();
        block.get(4).operands[0] = skip;
        code.checkValidOffsets(body);
        body.setModified();
        ((Tag)abc.parentTag).setModified(true);
    }

    private static SWF read(String path) throws Exception {
        try (var in = Files.newInputStream(Path.of(path))) { return new SWF(in, false); }
    }

    public static void main(String[] args) throws Exception {
        var swf = read(args[0]);
        var abc = cache(swf);
        int ctor = abc.instance_info.get(abc.findClassByName(DISK_CACHE)).iinit_index;
        var original = abc.bodies.stream().map(b -> b.getCodeBytes()).toList();
        int configure = markGameCache(abc);
        patch(abc);
        swf.compression = SWFCompression.NONE;
        try (var out = Files.newOutputStream(Path.of(args[1]))) { swf.saveTo(out); }
        var result = cache(read(args[1]));
        if (result.bodies.size() != original.size()) throw new IllegalStateException("Method count changed");
        for (int i = 0; i < original.size(); i++) {
            var body = result.bodies.get(i);
            if (Arrays.equals(original.get(i), body.getCodeBytes()) == (body.method_info == ctor || body.method_info == configure))
                throw new IllegalStateException("Unexpected change at " + body.method_info);
        }
        System.out.println("Verified only DiskCache and ResourceManager.configure changed in the cache ABC");
        System.exit(0);
    }
}
