import com.jpexs.decompiler.flash.SWF;
import com.jpexs.decompiler.flash.SWFCompression;
import com.jpexs.decompiler.flash.abc.ABC;
import com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instruction;
import com.jpexs.decompiler.flash.abc.types.Multiname;
import com.jpexs.decompiler.flash.abc.types.traits.*;
import com.jpexs.decompiler.flash.tags.Tag;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;

/** Add an independent, opt-in Bots setting using the form's existing checkbox control. */
public final class PatchBattleBots {
    private static final String BASE = "1f7038b645672eae44ee231aa2f97e953e6f240e8411a6f1f902ce3c4ea3f5da";
    private static final int DRONES = 48642, ENABLED = 50668, WIRE = 50807;
    private static final int SUPPLIES = 46989, CRYSTALS = 46991;
    private final ABC abc;

    private PatchBattleBots(ABC abc) { this.abc = abc; }

    private int field(Traits traits, int original, String name) {
        var pool = abc.constants;
        var template = (TraitSlotConst)traits.traits.stream()
                .filter(t -> t.name_index == original).findFirst().orElseThrow();
        int ns = pool.getMultiname(original).namespace_index;
        var slot = new TraitSlotConst();
        slot.type_index = template.type_index;
        slot.name_index = pool.addMultiname(Multiname.createQName(false, pool.getStringId(name, true), ns));
        // Auto-assign a slot after the existing fields. Boolean defaults to false.
        traits.traits.add(slot);
        return slot.name_index;
    }

    // Duplicate a straight-line block of the original method, keeping branch targets valid.
    private void copy(int method, int from, int to, Map<Integer,Integer> names) throws Exception {
        var body = abc.findBody(method);
        var code = body.getCode();
        var extra = new ArrayList<AVM2Instruction>();
        for (int i = code.adr2pos(from); i < code.adr2pos(to); ++i) {
            var ins = code.code.get(i).clone();
            String op = ins.definition.instructionName;
            if (op.equals("pushtrue")) ins = new AVM2Instruction(0, 0x27, null); // pushfalse
            else if (op.equals("pushstring")) ins.operands[0] = abc.constants.getStringId("Bots", true);
            else if (op.endsWith("property")) ins.operands[0] = names.getOrDefault(ins.operands[0], ins.operands[0]);
            extra.add(ins);
        }
        body.insertAll(code.adr2pos(to), extra);
        body.markOffsets();
        code.checkValidOffsets(body);
        body.setModified();
    }

    private void patch() throws Exception {
        int view = abc.findClassByName("alternativa.tanks.view.battlecreate.CreateBattleFormView");
        int box = field(abc.instance_info.get(view).instance_traits, DRONES, "_botsCheckBox");
        int enabled = field(abc.class_info.get(view).static_traits, ENABLED, "botsEnabled");
        var pool = abc.constants;
        int wire = pool.addMultiname(Multiname.createMultiname(false, pool.getStringId("botsEnabled", true),
                pool.getMultiname(WIRE).namespace_set_index));
        var names = Map.of(DRONES, box, ENABLED, enabled, WIRE, wire);
        copy(31806, 1269, 1329, names); // init
        copy(31807, 504, 526, names);   // add listener
        copy(31808, 504, 526, names);   // remove listener
        copy(31820, 51, 61, names);     // reset
        copy(31844, 160, 175, Map.of(DRONES, box, 50665, enabled)); // destroy
        copy(31871, 42, 59, names);     // onBattleFeaturesChange
        copy(31544, 241, 254, names);   // battle_create JSON

        // The compact layout puts Alterations in the left column. Anchor it to
        // Bots there, preserving the original right column on taller displays.
        var layout = abc.findBody(31846).getCode();
        var anchor = layout.adr2ins(1201);
        if (anchor.operands[0] != SUPPLIES) throw new IllegalStateException("Layout changed");
        anchor.operands[0] = box;
        copy(31846, 892, 934, Map.of(SUPPLIES, box, CRYSTALS, SUPPLIES));
        ((Tag)abc.parentTag).setModified(true);
    }

    public static void main(String[] args) throws Exception {
        var path = Path.of(args[0]);
        var hash = MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(path));
        if (!BASE.equals(HexFormat.of().formatHex(hash))) throw new IllegalArgumentException("Unexpected base library");
        SWF swf;
        try (var in = Files.newInputStream(path)) { swf = new SWF(in, false); }
        var game = swf.getAbcList().stream().map(t -> t.getABC())
                .filter(a -> a.findClassByName("alternativa.tanks.view.battlecreate.CreateBattleFormView") >= 0)
                .findFirst().orElseThrow();
        new PatchBattleBots(game).patch();
        swf.compression = SWFCompression.NONE;
        try (var out = Files.newOutputStream(Path.of(args[1]))) { swf.saveTo(out); }
        System.exit(0);
    }
}
