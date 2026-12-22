import com.jpexs.decompiler.flash.SWF;
import com.jpexs.decompiler.flash.SWFCompression;
import com.jpexs.decompiler.flash.abc.ABC;
import com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instruction;
import com.jpexs.decompiler.flash.abc.types.MethodBody;
import com.jpexs.decompiler.flash.abc.types.traits.TraitMethodGetterSetter;
import com.jpexs.decompiler.flash.tags.Tag;
import java.nio.file.*;
import java.util.List;
import static com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instructions.*;

public class PatchSpecialCards {
    static final String LIST = "alternativa.tanks.gui.garagelist.GarageList";
    static final String RECEIPT = "era2019.purchase.FullAccountWindow";

    static AVM2Instruction op(int code, int... args) {
        return new AVM2Instruction(0, code, args);
    }

    static MethodBody addItem(ABC abc) {
        var list = abc.instance_info.get(abc.findClassByName(LIST));
        for (var trait : list.instance_traits.traits) {
            if (trait instanceof TraitMethodGetterSetter m &&
                "addItem".equals(abc.constants.getString(abc.constants.getMultiname(m.name_index).name_index)))
                return abc.findBody(m.method_info);
        }
        throw new IllegalStateException("Missing GarageList.addItem");
    }

    static void patch(ABC abc) throws Exception {
        var pool = abc.constants;
        int helper = pool.getQnameId("SpecialCards", 22, "era2019.garage", true);
        var add = addItem(abc);
        var receipt = abc.findBody(abc.instance_info.get(abc.findClassByName(RECEIPT)).iinit_index);
        var entry = receipt.getCode().adr2ins(0x4de);
        if (!entry.definition.instructionName.equals("getlocal") || entry.operands[0] != 18 ||
            !add.getCode().code.get(1).definition.instructionName.equals("pushscope"))
            throw new IllegalStateException("Unexpected base library");
        add.insertAll(2, List.of(op(GetLex,helper), op(GetLocal1),
            op(CallPropVoid,pool.getPublicQnameId("style",true),1)));
        // All package branches converge here. Keep kind on the stack for the Rename check.
        receipt.insertAll(receipt.getCode().adr2pos(0x4de)+1, List.of(
            op(GetLex,helper), op(GetLocal1), op(GetLocal,16), op(GetLocal,12),
            op(CallProperty,pool.getPublicQnameId("receiptRows",true),3),
            op(Coerce,pool.getPublicQnameId("Array",true)), op(SetLocal,16)));
        for (var body : List.of(add,receipt)) {
            body.markOffsets();
            body.getCode().checkValidOffsets(body);
            body.setModified();
        }
        ((Tag)abc.parentTag).setModified(true);
    }

    public static void main(String[] args) throws Exception {
        SWF swf;
        try (var in = Files.newInputStream(Path.of(args[0]))) { swf = new SWF(in,false); }
        patch(swf.getAbcList().stream().map(t -> t.getABC())
            .filter(a -> a.findClassByName(LIST) >= 0).findFirst().orElseThrow());
        swf.compression = SWFCompression.NONE;
        try (var out = Files.newOutputStream(Path.of(args[1]))) { swf.saveTo(out); }
        System.exit(0);
    }
}
