package era2019.containers {
    import flash.display.Bitmap;
    import flash.display.BitmapData;
    import flash.display.Loader;
    import flash.events.Event;
    import flash.events.IOErrorEvent;
    import flash.events.SecurityErrorEvent;
    import flash.utils.ByteArray;
    import flash.utils.getDefinitionByName;
    import flash.utils.getTimer;

    public final class ContainerBatchArt {
        private static const SHA:String = "2ffcd7111ac31a61c40f87de2f0f45a7b906217c7684931f753ab0831c05b84c";
        private static const SIZE:int = 832496;
        private static const URL:String = "https://github.com/RebarFw/Tanki-Era-/releases/download/resource-cache-v1/" + SHA + ".tpk";
        private static const PATH:String = "packages/" + SHA + ".tpk";
        private static const FILES:Array = ["5-closed.png", "5-open.png", "15-closed.png", "15-open.png", "light.png"];

        private static var artwork:Object;
        private static var pending:Boolean;
        private static var retryAfter:int;

        public static function get images():Object { return artwork; }
        public static function get loading():Boolean { return pending; }

        public static function load():void {
            if (artwork != null || pending || getTimer() < retryAfter) return;
            pending = true;
            try {
                var DiskCache:Class = getDefinitionByName("tanki.cache.DiskCache") as Class;
                var cache:Object = new DiskCache("container-art-v1");
                var transfers:Object = getDefinitionByName("tanki.cache.CacheTransfers");
                cache.acquire(SHA, function(release:Function):void {
                    function fail(message:String):void {
                        release();
                        failed(message);
                    }

                    function readPackage():void {
                        var bytes:ByteArray;
                        try {
                            bytes = cache.read(PATH);
                        } catch (error:Error) {
                            fail(error.message);
                            return;
                        }
                        release();
                        cache.flushReceipts(function():void {});
                        decode(bytes);
                    }

                    cache.verify(PATH, SIZE, SHA, function(valid:Boolean):void {
                        if (valid) {
                            readPackage();
                            return;
                        }
                        transfers.download(cache, URL, function(temp:String):void {
                            try {
                                cache.promoteTemporary(temp, PATH);
                                cache.rememberVerified(PATH, SIZE, SHA);
                            } catch (error:Error) {
                                transfers.discard(cache, temp);
                                fail(error.message);
                                return;
                            }
                            readPackage();
                        }, fail, {url:URL, sha256:SHA, size:SIZE});
                    });
                }, failed);
            } catch (error:Error) {
                failed(error.message);
            }
        }

        private static function failed(message:String):void {
            pending = false;
            retryAfter = getTimer() + 30000;
        }

        private static function decode(bytes:ByteArray):void {
            var members:Object = {};
            var decoded:Object = {};
            var start:uint;
            var next:int;

            function decodeNext():void {
                if (next == FILES.length) {
                    artwork = decoded;
                    pending = false;
                    return;
                }

                var name:String = FILES[next++];
                var member:Object = members["containers/" + name];
                var loader:Loader = new Loader();
                var png:ByteArray = new ByteArray();

                function cleanup():void {
                    loader.contentLoaderInfo.removeEventListener(Event.COMPLETE, received);
                    loader.contentLoaderInfo.removeEventListener(IOErrorEvent.IO_ERROR, rejected);
                    loader.contentLoaderInfo.removeEventListener(SecurityErrorEvent.SECURITY_ERROR, rejected);
                    loader.unload();
                }

                function reject(message:String):void {
                    cleanup();
                    for each (var bitmap:BitmapData in decoded) bitmap.dispose();
                    failed(message);
                }

                function rejected(event:Event):void { reject(event.toString()); }

                function received(event:Event):void {
                    try {
                        var image:BitmapData = Bitmap(loader.content).bitmapData;
                        var light:Boolean = name == "light.png";
                        if (image.width != (light ? 637 : 570) || image.height != (light ? 551 : 368)) {
                            throw new Error("Unexpected container artwork dimensions");
                        }
                        decoded[name] = image.clone();
                    } catch (error:Error) {
                        reject(error.message);
                        return;
                    }
                    cleanup();
                    decodeNext();
                }

                try {
                    if (member == null || member.offset < 0 || member.size <= 0 ||
                        start + member.offset + member.size > bytes.length) {
                        throw new Error("Invalid container artwork package member");
                    }
                    bytes.position = start + member.offset;
                    bytes.readBytes(png, 0, member.size);
                    loader.contentLoaderInfo.addEventListener(Event.COMPLETE, received);
                    loader.contentLoaderInfo.addEventListener(IOErrorEvent.IO_ERROR, rejected);
                    loader.contentLoaderInfo.addEventListener(SecurityErrorEvent.SECURITY_ERROR, rejected);
                    loader.loadBytes(png);
                } catch (error:Error) {
                    reject(error.message);
                }
            }

            try {
                if (bytes.readUTFBytes(4) != "TEPK" || bytes.readUnsignedByte() != 1) {
                    throw new Error("Unsupported container artwork package");
                }
                var size:uint = bytes.readUnsignedInt();
                var index:Object = JSON.parse(bytes.readUTFBytes(size));
                start = bytes.position;
                for each (var member:Object in index.files) members[member.path] = member;
            } catch (error:Error) {
                failed(error.message);
                return;
            }
            decodeNext();
        }
    }
}
