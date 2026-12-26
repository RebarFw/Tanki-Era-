import com.jpexs.decompiler.flash.SWF;
import com.jpexs.decompiler.flash.SWFCompression;
import com.jpexs.decompiler.flash.abc.ABC;
import com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instruction;
import com.jpexs.decompiler.flash.abc.types.Namespace;
import com.jpexs.decompiler.flash.abc.types.traits.Trait;
import com.jpexs.decompiler.flash.abc.types.traits.TraitMethodGetterSetter;
import com.jpexs.decompiler.flash.abc.types.traits.Traits;
import com.jpexs.decompiler.flash.tags.Tag;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.List;
import static com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instructions.*;

/** Format the garage's scaled hull power without changing its numerical calculator. */
public final class PatchHullPower {
    private static final String BASE = "a2271bdfd13510cc1f8ee2ba0890d9198d42a258c30e5f8eb22b4fc301a2a05c";
    private static final String VALUE = "alternativa.tanks.model.item.upgradable.UpgradableItemPropertyValue";
    private static final String PROPERTY = "projects.tanks.client.garage.models.item.properties.ItemGarageProperty";

    private static AVM2Instruction op(int instruction, int... operands) {
        return new AVM2Instruction(0, instruction, operands);
    }

    private static Trait member(ABC abc, Traits traits, String name) {
        for (var trait : traits.traits) {
            if (name.equals(abc.constants.getString(abc.constants.getMultiname(trait.name_index).name_index)))
                return trait;
        }
        throw new IllegalStateException("Missing member " + name);
    }

    private static void patch(ABC abc) throws Exception {
        var methods = abc.instance_info.get(abc.findClassByName(VALUE)).instance_traits;
        var getValue = (TraitMethodGetterSetter)member(abc, methods, "getValue");
        var body = abc.findBody(getValue.method_info);
        var code = body.getCode();
        var end = code.code.getLast();
        if (end.definition.instructionCode != ReturnValue)
            throw new IllegalStateException("Unexpected getValue body");

        // The calculator returns text. Only HULL_POWER needs the decimal tail from
        // acceleration * 100 removed. String(Number(...)) drops trailing zeroes.
        var pool = abc.constants;
        int type = abc.findClassByName(PROPERTY);
        int propertyType = abc.instance_info.get(type).name_index;
        int hullPower = member(abc, abc.class_info.get(type).static_traits, "HULL_POWER").name_index;
        int getProperty = member(abc, methods, "getProperty").name_index;
        int fixed = pool.getQnameId("toFixed", Namespace.KIND_NAMESPACE,
            "http://adobe.com/AS3/2006/builtin", false);
        if (fixed <= 0) throw new IllegalStateException("Missing Number.toFixed");
        var format = List.of(op(ConvertD), op(PushByte, 2), op(CallProperty, fixed, 1),
                             op(ConvertD), op(ConvertS));
        int skip = format.stream().mapToInt(AVM2Instruction::getBytesLength).sum();
        var branch = op(IfStrictNe, skip);
        int index = code.code.size() - 1;
        code.code.addAll(index, format);
        code.code.addAll(index, List.of(
            op(GetLocal0), op(CallProperty, getProperty, 0),
            op(GetLex, propertyType), op(GetProperty, hullPower),
            branch));
        body.max_stack = Math.max(body.max_stack, 3);  // text and both operands of the property check
        body.markOffsets();
        code.checkValidOffsets(body);
        if (branch.getOffsets().getFirst() != end.getAddress())
            throw new IllegalStateException("Other properties must return the original text");
        body.setModified();
        ((Tag)abc.parentTag).setModified(true);
    }

    public static void main(String[] args) throws Exception {
        var base = Path.of(args[0]);
        var digest = MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(base));
        if (!BASE.equals(HexFormat.of().formatHex(digest)))
            throw new IllegalArgumentException("Unexpected base library");
        SWF swf;
        try (var in = Files.newInputStream(base)) { swf = new SWF(in, false); }
        patch(swf.getAbcList().stream().map(t -> t.getABC())
            .filter(abc -> abc.findClassByName(VALUE) >= 0).findFirst().orElseThrow());
        swf.compression = SWFCompression.NONE;
        try (var out = Files.newOutputStream(Path.of(args[1]), StandardOpenOption.CREATE_NEW)) {
            swf.saveTo(out);
        }
        System.exit(0);
    }
}
