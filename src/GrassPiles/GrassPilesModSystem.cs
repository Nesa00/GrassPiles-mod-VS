using System.Linq;
using Vintagestory.API.Client;
using Vintagestory.API.Common;

namespace GrassPiles
{
    public class GrassPilesModSystem : ModSystem
    {
        public const bool DebugChat = true;
        public const string PileBlockCode = "grasspiles:densegrasspile";
        public const string DefaultGrassCode = "drygrass";

        public static readonly string[] SupportedGrassPaths =
        {
            "drygrass"
        };

        private ICoreClientAPI clientApi;
        private long keyLogListenerId;
        private string lastCombo = "NONE";

        public override void Start(ICoreAPI api)
        {
            base.Start(api);
            api.RegisterBlockClass("BlockDenseGrassPile", typeof(BlockGrassPile));
            api.RegisterBlockEntityClass("DenseGrassPile", typeof(BlockEntityGrassPile));
            api.RegisterCollectibleBehaviorClass("DenseGrassPilePlace", typeof(GrassPilePlaceBehavior));
        }

        public override void StartClientSide(ICoreClientAPI capi)
        {
            base.StartClientSide(capi);
            clientApi = capi;
            keyLogListenerId = capi.Event.RegisterGameTickListener(OnClientKeyTick, 50);
            LogChat(capi.World, "Key logger active (press Ctrl, Shift, or Ctrl + Shift)");
        }

        private void OnClientKeyTick(float dt)
        {
            if (!DebugChat || clientApi == null) return;

            bool physCtrl = IsPhysicalCtrlDown(clientApi);
            bool physShift = IsPhysicalShiftDown(clientApi);

            string combo = (physCtrl, physShift) switch
            {
                (true, true) => "Ctrl + Shift",
                (true, false) => "ONLY Ctrl",
                (false, true) => "ONLY Shift",
                _ => "NONE"
            };

            if (combo == lastCombo) return;
            lastCombo = combo;

            if (combo != "NONE")
            {
                var controls = clientApi.World?.Player?.Entity?.Controls;
                bool vsCtrl = controls?.CtrlKey ?? false;
                bool vsShift = controls?.ShiftKey ?? false;

                LogChat(clientApi.World, $"{combo} pressed | Controls(Ctrl={vsCtrl}, Shift={vsShift})");
            }
        }

        public override void AssetsFinalize(ICoreAPI api)
        {
            base.AssetsFinalize(api);

            foreach (string path in SupportedGrassPaths)
            {
                Item item = GetGrassItem(api.World, path);
                if (item == null) continue;

                var behaviors = item.CollectibleBehaviors.ToList();
                behaviors.Insert(0, new GrassPilePlaceBehavior(item));
                item.CollectibleBehaviors = behaviors.ToArray();
            }
        }

        public override void Dispose()
        {
            if (clientApi != null && keyLogListenerId != 0)
            {
                clientApi.Event.UnregisterGameTickListener(keyLogListenerId);
                keyLogListenerId = 0;
            }
            clientApi = null;

            base.Dispose();
            BlockEntityGrassPile.ClearMeshCache();
        }

        public static bool IsPhysicalCtrlDown(ICoreAPI api)
        {
            if (api is ICoreClientAPI capi)
            {
                return capi.Input.KeyboardKeyState[(int)GlKeys.LControl]
                    || capi.Input.KeyboardKeyState[(int)GlKeys.RControl];
            }
            return false;
        }

        public static bool IsPhysicalShiftDown(ICoreAPI api)
        {
            if (api is ICoreClientAPI capi)
            {
                return capi.Input.KeyboardKeyState[(int)GlKeys.LShift]
                    || capi.Input.KeyboardKeyState[(int)GlKeys.RShift];
            }
            return false;
        }

        public static Item GetGrassItem(IWorldAccessor world, string itemCode)
        {
            return world?.GetItem(new AssetLocation("game:" + itemCode));
        }

        public static string GetGrassName(IWorldAccessor world, string itemCode)
        {
            Item item = GetGrassItem(world, itemCode);
            return item != null ? new ItemStack(item).GetName() : itemCode;
        }

        public static void LogChat(IWorldAccessor world, string message)
        {
            if (!DebugChat || world?.Api == null) return;

            world.Api.Logger.Notification($"[GrassPiles] {message}");

            if (world.Api is ICoreClientAPI capi)
            {
                capi.ShowChatMessage($"[GrassPiles] {message}");
            }
        }
    }
}