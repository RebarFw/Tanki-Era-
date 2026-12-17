import com.jpexs.decompiler.flash.SWF;
import com.jpexs.decompiler.flash.SWFCompression;
import com.jpexs.decompiler.flash.abc.ABC;
import com.jpexs.decompiler.flash.abc.types.Namespace;
import com.jpexs.decompiler.flash.tags.Tag;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.zip.ZipFile;

/** Substitute the preview sprite in BattleInfoParamsView, leaving all other UI layers alone. */
public final class PatchBattlePreview {
    private static final String BASE = "ee25e65f4910458e34e3e74bd71c5a7f129eef58bbb04e84295ba538e05ca383";
    private static final String VIEW = "alternativa.tanks.view.battleinfo.BattleInfoParamsView";
    private static final String PREVIEW = "era.ui.preview.BattlePreview";

    private static ABC block(SWF swf, String name) {
        return swf.getAbcList().stream().map(t -> t.getABC())
            .filter(abc -> abc.findClassByName(name) >= 0).findFirst().orElseThrow();
    }

    private static void replacePreview(ABC abc) throws Exception {
        var view = abc.instance_info.get(abc.findClassByName(VIEW));
        var constructor = abc.findBody(view.iinit_index);
        var code = constructor.getCode();
        // this.preview = new Sprite()  ->  this.preview = new BattlePreview()
        var lookup = code.adr2ins(364);
        var create = code.adr2ins(368);
        var store = code.adr2ins(373);
        var pool = abc.constants;
        int sprite = pool.getQnameId("Sprite", Namespace.KIND_PACKAGE, "flash.display", false);
        if (!lookup.definition.instructionName.equals("findpropstrict") || lookup.operands[0] != sprite ||
            !create.definition.instructionName.equals("constructprop") || create.operands[0] != sprite ||
            create.operands[1] != 0 || !store.definition.instructionName.equals("initproperty") ||
            !pool.getString(pool.getMultiname(store.operands[0]).name_index).equals("preview"))
            throw new IllegalStateException("Unexpected preview constructor");

        int preview = pool.getQnameId("BattlePreview", Namespace.KIND_PACKAGE, "era.ui.preview", true);
        lookup.operands[0] = create.operands[0] = preview;
        constructor.markOffsets();
        code.checkValidOffsets(constructor);
        constructor.setModified();
        ((Tag)abc.parentTag).setModified(true);
    }

    public static void main(String[] args) throws Exception {
        var base = Path.of(args[0]);
        var digest = MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(base));
        if (!BASE.equals(HexFormat.of().formatHex(digest)))
            throw new IllegalArgumentException("Unexpected base library");
        SWF swf;
        try (var in = Files.newInputStream(base)) { swf = new SWF(in, false); }
        var game = block(swf, VIEW);
        replacePreview(game);
        try (var zip = new ZipFile(args[1]); var in = zip.getInputStream(zip.getEntry("library.swf"))) {
            var helper = block(new SWF(in, false), PREVIEW);
            if (helper.instance_info.size() != 1) throw new IllegalArgumentException("Unexpected SWC classes");
            var tag = (Tag)helper.parentTag;
            tag.setSwf(swf);
            swf.addTag(swf.indexOfTag((Tag)game.parentTag), tag);
            swf.compression = SWFCompression.NONE;
            try (var out = Files.newOutputStream(Path.of(args[2]))) { swf.saveTo(out); }
        }
        System.exit(0);
    }
}
