import com.jpexs.decompiler.flash.SWF;
import com.jpexs.decompiler.flash.SWFCompression;
import com.jpexs.decompiler.flash.abc.ABC;
import com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instruction;
import com.jpexs.decompiler.flash.abc.types.MethodBody;
import com.jpexs.decompiler.flash.abc.types.traits.TraitMethodGetterSetter;
import com.jpexs.decompiler.flash.tags.Tag;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HexFormat;

/** Release the previous container's label before laying out a different garage item. */
public final class PatchSpecialItemTitle {
    private static final String BASE = "32a7ccfd1022b3f4fcb5a7b7edaede3c75833d17a2136f2c9cf27c807442b830";
    private static final String PANEL = "alternativa.tanks.gui.ItemInfoPanel";

    private static MethodBody method(ABC abc, String name) {
        var panel = abc.instance_info.get(abc.findClassByName(PANEL));
        for (var trait : panel.instance_traits.traits) {
            if (trait instanceof TraitMethodGetterSetter m &&
                name.equals(abc.constants.getString(abc.constants.getMultiname(m.name_index).name_index)))
                return abc.findBody(m.method_info);
        }
        throw new IllegalStateException("Missing ItemInfoPanel." + name);
    }

    private static void patch(ABC abc) throws Exception {
        var show = method(abc, "showItemInfo");
        var code = show.getCode();
        var sameItem = code.adr2ins(441);
        var afterChange = code.adr2ins(459);
        if (!sameItem.definition.instructionName.equals("ifeq") ||
            sameItem.getOffsets().get(0) != afterChange.getAddress())
            throw new IllegalStateException("Unexpected item comparison");

        // Reuse destroy()'s ContainerIntegration.unbind(this) inside the existing
        // item-change branch. setButtonsPosition() calls layout() before bind(),
        // so waiting for bind() lets the old count overwrite the new title.
        var destroy = method(abc, "destroy").getCode();
        var unbind = destroy.code.subList(destroy.adr2pos(2), destroy.adr2pos(21))
            .stream().map(AVM2Instruction::clone).toList();
        show.insertAll(code.adr2pos(445), unbind);
        show.markOffsets();
        code.checkValidOffsets(show);
        if (sameItem.getOffsets().get(0) != afterChange.getAddress())
            throw new IllegalStateException("Same-item refresh must skip unbind");
        show.setModified();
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
            .filter(abc -> abc.findClassByName(PANEL) >= 0).findFirst().orElseThrow());
        swf.compression = SWFCompression.NONE;
        try (var out = Files.newOutputStream(Path.of(args[1]))) { swf.saveTo(out); }
        System.exit(0);
    }
}
