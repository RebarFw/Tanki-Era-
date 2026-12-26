import com.jpexs.decompiler.flash.SWF;
import com.jpexs.decompiler.flash.SWFCompression;
import com.jpexs.decompiler.flash.abc.ABC;
import com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instruction;
import com.jpexs.decompiler.flash.abc.types.MethodBody;
import com.jpexs.decompiler.flash.abc.types.traits.TraitMethodGetterSetter;
import com.jpexs.decompiler.flash.tags.Tag;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import static com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instructions.*;

/** Add the paint star to recycled cells and pin favorites after the native garage sort. */
public final class PatchPaintFavorites {
    private static final String LIST = "alternativa.tanks.gui.garagelist.GarageList";

    private static AVM2Instruction op(int code, int... args) {
        return new AVM2Instruction(0, code, args);
    }

    private static MethodBody method(ABC abc, String type, String name) {
        for (var trait : abc.instance_info.get(abc.findClassByName(type)).instance_traits.traits) {
            if (trait instanceof TraitMethodGetterSetter m &&
                name.equals(abc.constants.getString(abc.constants.getMultiname(m.name_index).name_index)))
                return abc.findBody(m.method_info);
        }
        throw new IllegalStateException("Missing " + type + "." + name);
    }

    private static void patch(ABC abc) throws Exception {
        var pool = abc.constants;
        int helper = pool.getQnameId("PaintFavorites", 22, "era2019.garage", true);
        var bind = method(abc, LIST + "Renderer", "data");
        var sort = method(abc, LIST, "sort");
        var provider = sort.getCode().adr2ins(115);
        if (bind.getCode().adr2ins(30).definition.instructionCode != ReturnVoid ||
            sort.getCode().adr2ins(184).definition.instructionCode != ReturnVoid ||
            provider.definition.instructionCode != GetProperty ||
            !"dp".equals(pool.getString(pool.getMultiname(provider.operands[0]).name_index)))
            throw new IllegalStateException("Unexpected garage code");

        bind.insertAll(bind.getCode().adr2pos(30), List.of(op(GetLex, helper), op(GetLocal0),
            op(GetLocal1), op(CallPropVoid, pool.getPublicQnameId("bind", true), 2)));
        bind.max_stack = Math.max(bind.max_stack, 3);
        sort.insertAll(sort.getCode().adr2pos(184), List.of(op(GetLex, helper), op(GetLocal0),
            provider.clone(), op(CallPropVoid, pool.getPublicQnameId("prioritize", true), 1)));
        for (var body : List.of(bind, sort)) {
            body.markOffsets();
            body.getCode().checkValidOffsets(body);
            body.setModified();
        }
        ((Tag)abc.parentTag).setModified(true);
    }

    public static void main(String[] args) throws Exception {
        SWF swf;
        try (var in = Files.newInputStream(Path.of(args[0]))) { swf = new SWF(in, false); }
        patch(swf.getAbcList().stream().map(t -> t.getABC())
            .filter(abc -> abc.findClassByName(LIST) >= 0).findFirst().orElseThrow());
        swf.compression = SWFCompression.NONE;
        try (var out = Files.newOutputStream(Path.of(args[1]))) { swf.saveTo(out); }
        System.exit(0);
    }
}
