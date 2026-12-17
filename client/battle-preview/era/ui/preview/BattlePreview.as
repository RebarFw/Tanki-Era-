package era.ui.preview {
    import flash.display.Bitmap;
    import flash.display.BitmapData;
    import flash.display.Sprite;
    import flash.geom.Rectangle;

    /** The clipped artwork layer shared by Battle Info and Create Battle. */
    public final class BattlePreview extends Sprite {
        override public function set scrollRect(area:Rectangle):void {
            super.scrollRect = area;
            if (!area || area.isEmpty() || !numChildren) return;

            // The same layer also holds the loading indicator.
            var image:Bitmap = getChildAt(0) as Bitmap;
            if (!image || !image.bitmapData) return;
            var source:BitmapData = image.bitmapData;

            // Preserve the original crop when it fits, including after a resize
            // back from fullscreen. Always start with the source dimensions.
            if (source.rect.containsRect(area)) {
                image.scaleX = image.scaleY = 1;
                image.x = image.y = 0;
                image.smoothing = false;
                return;
            }

            var scale:Number = Math.max(1, area.width / source.width, area.height / source.height);
            image.scaleX = image.scaleY = scale;
            image.smoothing = scale > 1;
            // The existing scroll rectangle can have a negative origin.
            image.x = area.x + Math.round((area.width - image.width) / 2);
            image.y = area.y + Math.round((area.height - image.height) / 2);
        }
    }
}
