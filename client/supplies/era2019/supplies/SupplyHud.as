package era2019.supplies {
    /** One inventory initialization per battle, including automatic re-entry. */
    public final class SupplyHud {
        private static const MINE:int = 5;
        public static var withoutSupplies:Boolean = false;
        public static var lastBonusSlot:int = 0;

        public static function configure(inventory:Object):void {
            // Old servers and spectator inventories omit these flags.
            withoutSupplies = inventory.withoutSupplies === true;
            lastBonusSlot = inventory.withoutBonuses === true ? 0 : MINE;
        }
    }
}
