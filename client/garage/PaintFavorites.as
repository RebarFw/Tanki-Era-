package era2019.garage {
    import flash.display.Shape;
    import flash.display.Sprite;
    import flash.events.MouseEvent;
    import flash.filters.GlowFilter;
    import flash.net.SharedObject;
    import flash.utils.Dictionary;
    import flash.utils.getDefinitionByName;

    /** One star per visible owned paint. TileList recycles the cells across tabs. */
    public final class PaintFavorites extends Shape {
        private static const STAR:String = "garagePaintStar";
        private static var account:String;
        private static var storage:SharedObject;
        private static var favorites:Array = [];

        private var paint:String;
        private var starred:Boolean;
        private var hover:Boolean;
        private var pressed:Boolean;
        private var startX:Number;
        private var startY:Number;

        private static function ownedPaint(row:Object):Boolean {
            return row != null && row.garageElement && row.type != null &&
                row.type.name == "COLOR" && row.id != null && row.id.name;
        }

        private static function loadAccount():void {
            var controller:Object = getDefinitionByName("alternativa.tanks.gui.garagelist.GarageListController");
            var user:Object = controller.userPropertiesService;
            var id:String = user ? user.userId : null;
            if (account == id) return;
            account = id;
            favorites = [];
            storage = null;
            if (!id) return;
            try {
                storage = SharedObject.getLocal("garagePaintFavorites", "/");
                var saved:Array = storage.data["user_" + id] as Array;
                if (saved) favorites = saved.concat();
            } catch (error:Error) {
                // Storage can be disabled. Keep this session's stars in memory.
            }
        }

        // Run after the native sort so unstarred and shop rows retain their order.
        public static function prioritize(provider:Object):void {
            if (!provider.length || !ownedPaint(provider.getItemAt(0))) return;
            loadAccount();
            if (!favorites.length) return;
            var order:Dictionary = new Dictionary();
            var pinned:Boolean = false;
            for (var i:int = 0; i < provider.length; i++) {
                var row:Object = provider.getItemAt(i);
                var index:int = ownedPaint(row) ? favorites.indexOf(row.id.name) : -1;
                order[row] = index == -1 ? i : index - favorites.length;
                if (index >= 0) pinned = true;
            }
            if (pinned) provider.sort(function(a:Object, b:Object):Number {
                return order[a] - order[b];
            });
        }

        public static function bind(cell:Sprite, row:Object):void {
            var star:PaintFavorites = cell.getChildByName(STAR) as PaintFavorites;
            if (!ownedPaint(row)) {
                if (star) star.detach(cell);
                return;
            }
            loadAccount();
            if (!star) star = new PaintFavorites(cell);
            star.paint = row.id.name;
            star.starred = favorites.indexOf(star.paint) >= 0;
            star.pressed = star.hover = false;
            star.draw();
        }

        public function PaintFavorites(cell:Sprite) {
            name = STAR;
            // Each garage card is 200 by 130 inside a 203-pixel column.
            x = 184;
            y = 113;
            cell.addChild(this);
            // CellRenderer disables mouseChildren. Intercept the star before
            // TileList dispatches selection and double-click equip events.
            cell.addEventListener(MouseEvent.MOUSE_DOWN, down);
            cell.addEventListener(MouseEvent.MOUSE_MOVE, move);
            cell.addEventListener(MouseEvent.ROLL_OUT, leave);
            cell.addEventListener(MouseEvent.CLICK, click, false, 100);
            cell.addEventListener(MouseEvent.DOUBLE_CLICK, doubleClick, false, 100);
        }

        private function detach(cell:Sprite):void {
            cell.removeEventListener(MouseEvent.MOUSE_DOWN, down);
            cell.removeEventListener(MouseEvent.MOUSE_MOVE, move);
            cell.removeEventListener(MouseEvent.ROLL_OUT, leave);
            cell.removeEventListener(MouseEvent.CLICK, click);
            cell.removeEventListener(MouseEvent.DOUBLE_CLICK, doubleClick);
            cell.removeChild(this);
        }

        private function draw():void {
            graphics.clear();
            if (hover && !starred) graphics.lineStyle(1, 0xFFCB33);
            graphics.beginFill(starred ? (hover ? 0xFFE36A : 0xFFBD00) : 0, starred ? 1 : 0.52);
            for (var i:int = 0; i < 10; i++) {
                var angle:Number = (i - 2.5) * Math.PI / 5;
                var r:Number = i % 2 ? 5.3 : 10;
                if (i == 0) graphics.moveTo(0, -r);
                else graphics.lineTo(r * Math.cos(angle), r * Math.sin(angle));
            }
            graphics.endFill();
            filters = starred || hover ? [new GlowFilter(0xFFB200, 0.55, 9, 9, 1.4, 2)] : [];
        }

        private function hit(e:MouseEvent):Boolean {
            return Math.abs(e.localX - x) <= 14 && Math.abs(e.localY - y) <= 14;
        }

        private function down(e:MouseEvent):void {
            pressed = hit(e);
            startX = e.stageX;
            startY = e.stageY;
        }

        private function dragged(e:MouseEvent):Boolean {
            return Math.abs(e.stageX - startX) >= 7 || Math.abs(e.stageY - startY) >= 7;
        }

        private function move(e:MouseEvent):void {
            if (pressed && dragged(e)) pressed = false;
            var inside:Boolean = hit(e);
            if (hover != inside) {
                hover = inside;
                draw();
            }
        }

        private function leave(e:MouseEvent):void {
            pressed = false;
            if (hover) {
                hover = false;
                draw();
            }
        }

        private function doubleClick(e:MouseEvent):void {
            if (hit(e)) e.stopImmediatePropagation();
        }

        private function click(e:MouseEvent):void {
            var toggle:Boolean = pressed && hit(e) && !dragged(e);
            if (!pressed && !hit(e)) return;
            e.stopImmediatePropagation();
            pressed = false;
            if (!toggle) return;

            var cell:Object = e.currentTarget;
            var tiles:Object = cell.listData.owner;
            var garage:Object = tiles.parent;
            var row:Object = cell.data;
            if (!ownedPaint(row) || row.id.name != paint || !garage) return;
            loadAccount();
            var index:int = favorites.indexOf(paint);
            starred = index == -1;
            if (starred) favorites.unshift(paint);
            else favorites.splice(index, 1);
            if (storage) {
                try {
                    storage.data["user_" + account] = favorites.concat();
                    storage.flush();
                } catch (error:Error) {
                    // A storage error must not block garage interaction.
                }
            }
            hover = false;
            draw();
            garage.sort();
            if (starred) garage.scrollTo(row.id);
        }
    }
}
