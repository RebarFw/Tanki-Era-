package era2019.garage {
    public final class SpecialCards {
        // Only renderer data is changed. The controller still owns the depot and store lists.
        public static function style(row:Object):void {
            var position:int;
            switch (row.id.id.low) {
                case 1962010: position = 1; break;
                case 1962011: position = 2; break;
                case 1142: position = 3; break;
                case 580104: position = 4; break;
                default: return;
            }
            row.sort = position;
            row.appearanceTime = 0;
            row.garageElement = false;
            if (row.rank < 0) row.rank = 0;
            row.crystalPrice = 0;
        }

        public static function receiptRows(receipt:Object, rows:Array, title:Object):Array {
            if (receipt.packageKind != "skin_containers") return rows;
            if (title != null) title.text = "SKIN CONTAINERS RECEIVED";
            return [
                ["Skin Containers", format(receipt.containers), false],
                ["New balance", format(receipt.containerBalance), false]
            ];
        }

        private static function format(value:Object):String {
            return String(value).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
        }
    }
}
