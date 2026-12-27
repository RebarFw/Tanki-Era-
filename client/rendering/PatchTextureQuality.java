import com.jpexs.decompiler.flash.SWF;
import com.jpexs.decompiler.flash.SWFCompression;
import com.jpexs.decompiler.flash.abc.ABC;
import com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instruction;
import com.jpexs.decompiler.flash.abc.types.MethodBody;
import com.jpexs.decompiler.flash.abc.types.traits.TraitMethodGetterSetter;
import com.jpexs.decompiler.flash.tags.Tag;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import static com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instructions.*;

/** Keep full-size bitmaps until a real create or upload error calls rescue(). */
public final class PatchTextureQuality {
    private static final String TYPE = "BattleGpuCare";
    private static final int COLD_MS = 15_000; // same as the first pass of trim()

    private static ABC gpu(SWF swf) {
        return swf.getAbcList().stream().map(t -> t.getABC())
            .filter(a -> a.findClassByName(TYPE) >= 0).findFirst().orElseThrow();
    }

    private static MethodBody method(ABC abc, String name) {
        var pool = abc.constants;
        for (var trait : abc.class_info.get(abc.findClassByName(TYPE)).static_traits.traits)
            if (trait instanceof TraitMethodGetterSetter m &&
                name.equals(pool.getString(pool.getMultiname(m.name_index).name_index)))
                return abc.findBody(m.method_info);
        throw new IllegalStateException("Missing " + name);
    }

    private static void removeRange(MethodBody body, int start, int end) throws Exception {
        var code = body.getCode();
        int from = code.adr2pos(start);
        for (int i = code.adr2pos(end) - 1; i >= from; --i) body.removeInstruction(i);
    }

    private static void patch(ABC abc) throws Exception {
        var bitmap = method(abc, "bitmap");
        var maintain = method(abc, "maintain");
        var code = maintain.getCode();
        if (bitmap.getCode().adr2ins(97).definition.instructionCode != ReturnValue ||
            bitmap.getCode().adr2ins(85).definition.instructionCode != FindPropertyStrict ||
            code.adr2ins(197).definition.instructionCode != SetSlot ||
            code.adr2ins(533).definition.instructionCode != Subtract ||
            code.adr2ins(537).definition.instructionCode != HasNext2 ||
            code.adr2ins(596).definition.instructionCode != ReturnVoid ||
            code.adr2ins(898).definition.instructionCode != FindPropertyStrict ||
            code.adr2ins(963).definition.instructionCode != ReturnVoid)
            throw new IllegalStateException("Unexpected renderer layout");

        // Use the existing allocate(ctx,w,h,"bgra",false) path, including trim/retry.
        // Process-private memory counts non-GPU data and cannot predict a failed upload.
        removeRange(bitmap, 2, 85);

        // A rescued texture becomes eligible for re-creation even if the process
        // working set stays high. Keep the error cooldown, binding checks, and
        // one-at-a-time upgrade budget. Cold eviction must not starve recovery.
        removeRange(maintain, 825, 898);
        maintain.removeInstruction(code.adr2pos(596));

        // In the proactive sweep, skip recently drawn resources even if the device
        // unbound them at the end of its frame. Reuse now - int(used[r]) from the
        // old tie breaker to preserve the private namespaces and local variables.
        var next = code.adr2ins(537);
        var guard = new ArrayList<AVM2Instruction>();
        for (var op : code.code.subList(code.adr2pos(514), code.adr2pos(534))) guard.add(op.clone());
        guard.add(new AVM2Instruction(0, PushShort, new int[]{COLD_MS}));
        var skip = new AVM2Instruction(0, IfLt, new int[]{0});
        guard.add(skip);
        maintain.insertAll(code.adr2pos(199), guard);
        maintain.markOffsets();
        skip.operands[0] = (int)(next.getAddress() - skip.getAddress() - skip.getBytesLength());
        for (var body : List.of(bitmap, maintain)) {
            body.markOffsets();
            body.getCode().checkValidOffsets(body);
            body.setModified();
        }
        ((Tag)abc.parentTag).setModified(true);
    }

    private static SWF read(String name) throws Exception {
        try (var input = Files.newInputStream(Path.of(name))) { return new SWF(input, false); }
    }

    public static void main(String[] args) throws Exception {
        var swf = read(args[0]);
        var abc = gpu(swf);
        var before = abc.bodies.stream().map(b -> b.getCodeBytes()).toList();
        var changed = List.of(method(abc, "bitmap").method_info, method(abc, "maintain").method_info);
        patch(abc);
        swf.compression = SWFCompression.NONE;
        try (var out = Files.newOutputStream(Path.of(args[1]))) { swf.saveTo(out); }
        var result = gpu(read(args[1]));
        if (result.bodies.size() != before.size()) throw new IllegalStateException("Method count changed");
        for (int i = 0; i < before.size(); ++i) {
            var body = result.bodies.get(i);
            if (Arrays.equals(before.get(i), body.getCodeBytes()) == changed.contains(body.method_info))
                throw new IllegalStateException("Unexpected method difference " + body.method_info);
            body.getCode().checkValidOffsets(body);
        }
        System.out.println("Verified only BattleGpuCare.bitmap and maintain changed in the renderer");
        System.exit(0);
    }
}
