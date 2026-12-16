import com.jpexs.decompiler.flash.SWF;
import com.jpexs.decompiler.flash.abc.ABC;
import com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instruction;
import com.jpexs.decompiler.flash.abc.types.MethodBody;
import com.jpexs.decompiler.flash.abc.types.Namespace;
import com.jpexs.decompiler.flash.abc.types.traits.TraitMethodGetterSetter;
import com.jpexs.decompiler.flash.tags.DoABC2Tag;
import com.jpexs.decompiler.flash.tags.Tag;
import java.nio.file.*;
import java.util.*;
import java.util.zip.ZipFile;
import java.security.MessageDigest;
import static com.jpexs.decompiler.flash.abc.avm2.instructions.AVM2Instructions.*;

/** Apply the HUD changes to the compact v1.4 player library. */
public final class PatchSupplyHud {
    private static final String BASE = "c8a7edccaf75bbbe755f056bf9f2cff910a273b72c36e1c7d2fbee9a26534d5d";
    private static final String HELPER = "era2019.supplies.SupplyHud";
    private final ABC abc;
    private final int hud, disabled;

    private PatchSupplyHud(ABC abc) {
        this.abc = abc;
        hud = abc.constants.getQnameId("SupplyHud", Namespace.KIND_PACKAGE, "era2019.supplies", true);
        disabled = member("withoutSupplies");
    }
    private int member(String name) { return abc.constants.getPublicQnameId(name, true); }
    private static AVM2Instruction op(int opcode, int... args) {
        return new AVM2Instruction(0, opcode, args);
    }
    private MethodBody body(int owner, int id, String name) {
        for (var trait : abc.instance_info.get(owner).instance_traits.traits) {
            if (trait instanceof TraitMethodGetterSetter m && m.method_info == id &&
                abc.constants.getString(abc.constants.getMultiname(m.name_index).name_index).equals(name))
                return abc.findBody(id);
        }
        throw new IllegalStateException("Missing method " + name);
    }
    private static AVM2Instruction at(MethodBody b, int address, String opcode) throws Exception {
        var i = b.getCode().adr2ins(address);
        if (i == null || !i.definition.instructionName.equals(opcode))
            throw new IllegalStateException("Expected " + opcode + " at " + address);
        return i;
    }
    private static void target(AVM2Instruction branch, AVM2Instruction dest) {
        branch.operands[0] = Math.toIntExact(dest.getAddress() - branch.getAddress() - branch.getBytesLength());
    }
    private static void insert(MethodBody body, AVM2Instruction dest, AVM2Instruction... instructions) {
        body.insertAll(body.getCode().code.indexOf(dest), List.of(instructions));
        body.max_stack = Math.max(body.max_stack, 3);
        body.markOffsets();
        body.setModified();
    }
    private void inventory() throws Exception {
        // Read the parsed init_inventory object before any of the slots are built.
        var packet = body(477, 30489, "onData");
        at(packet, 9845, "setslot");
        insert(packet, at(packet, 9847, "getscopeobject"), op(GetLex, hud), op(GetScopeObject, 1),
            op(GetSlot, 49), op(CallPropVoid, member("configure"), 1));

        // Preserve the existing visibility calculation (including the gold count)
        // in normal battles. Otherwise only visible slots contribute to centering.
        var resize = body(1282, 28149, "onResize");
        var normal = at(resize, 89, "getlocal");
        var visible = at(resize, 130, "setproperty");
        var useNormal = op(IfFalse, 0);
        var apply = op(Jump, 0);
        insert(resize, normal, op(GetLex, hud), op(GetProperty, disabled), useNormal,
            op(GetLocal, 5), op(GetLocal3), op(CallProperty, member("getSlotNumber"), 0),
            op(GetLex, hud), op(GetProperty, member("lastBonusSlot")), op(LessEquals), apply);
        target(useNormal, normal);
        target(apply, visible);
        ((Tag)abc.parentTag).setModified(true);
    }
    private void slots() throws Exception {
        // Keep both fields available to cooldown and count updates, but leave
        // them off the display list for the entire lifetime of an icon-only slot.
        var init = body(2, 382, "init");
        var key = at(init, 409, "getlocal1");
        var lock = at(init, 418, "getlocal1");
        var count = at(init, 427, "getlocal0");
        var end = at(init, 439, "getlocal0");
        var skipKey = op(IfTrue, 0);
        var skipCount = op(IfTrue, 0);
        insert(init, count, op(GetLex, hud), op(GetProperty, disabled), skipCount);
        insert(init, key, op(GetLex, hud), op(GetProperty, disabled), skipKey);
        target(skipKey, lock);
        target(skipCount, end);

        // Use the native gray overlay even when the player owns supplies.
        // This is a display check only. Inventory, pickups and timers are intact.
        var shade = body(2, 389, "needLock");
        insert(shade, at(shade, 9, "returnvalue"), op(GetLex, hud), op(GetProperty, disabled),
            op(BitOr), op(ConvertB));
        ((Tag)abc.parentTag).setModified(true);
    }
    private static ABC block(SWF swf, String name) {
        return swf.getAbcList().stream().map(t -> t.getABC()).filter(a -> a.findClassByName(name) >= 0)
            .findFirst().orElseThrow();
    }
    public static void main(String[] args) throws Exception {
        var input = Path.of(args[0]);
        var hash = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(input)));
        if (!hash.equals(BASE)) throw new IllegalArgumentException("Unexpected base library");
        SWF swf;
        try (var in = Files.newInputStream(input)) { swf = new SWF(in, false); }
        var slots = block(swf, "era2021.inventory.InventoryPanelSlot");
        var game = block(swf, "scpacker.server.models.inventory.ServerInventoryModel");
        new PatchSupplyHud(slots).slots();
        new PatchSupplyHud(game).inventory();
        try (var zip = new ZipFile(args[1]); var in = zip.getInputStream(zip.getEntry("library.swf"))) {
            var helper = block(new SWF(in, false), HELPER);
            if (helper.instance_info.size() != 1) throw new IllegalArgumentException("Unexpected helper classes");
            var tag = (DoABC2Tag)helper.parentTag;
            tag.setSwf(swf);
            swf.addTag(swf.indexOfTag((Tag)slots.parentTag), tag);
            try (var out = Files.newOutputStream(Path.of(args[2]))) {
                swf.compression = com.jpexs.decompiler.flash.SWFCompression.NONE;
                swf.saveTo(out);
            }
        }
        System.exit(0);
    }
}
