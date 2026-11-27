using System;
using System.Collections.Concurrent;
using System.Linq;
using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.Datastructures;
using Vintagestory.API.MathTools;

namespace GrassPiles
{
    public class BlockEntityGrassPile : BlockEntity
    {
        public const int ItemsPerLayer = 8;
        public const int BulkQuantity = 16;
        public const int MaxLayers = 16;
        public const int MaxCount = ItemsPerLayer * MaxLayers; // 128
        private const float LayerHeight = 1.0f / MaxLayers;    // 0.0625f per layer -> 16 layers = 1.0 full block

        private static readonly Vec3f CenterOrigin = new Vec3f(0.5f, 0f, 0.5f);
        private static readonly ConcurrentDictionary<string, MeshData> BaseMeshCache = new ConcurrentDictionary<string, MeshData>();

        public string ItemCode = GrassPilesModSystem.DefaultGrassCode;
        public int Count = 1;

        // 8-bundle criss-cross layer modeled in 3d.sw.py (voxel coordinates 0..16, 'XYZ' Euler degrees)
        private static readonly (float px, float py, float pz, float rx, float ry, float rz)[] LayerSlots =
        {
            (8.80f, 0.05f,  2.55f,    0.00f,    0.00f,   -1.00f),
            (9.83f, 1.85f, 15.28f,  -92.40f,   -0.22f,    3.12f),
            (8.00f, 0.00f,  6.15f, -178.03f,   -0.93f, -179.13f),
            (8.17f, 1.80f, 11.73f,   87.41f,    0.89f,  178.54f),
            (5.20f, 0.00f,  8.00f,    0.00f,  180.00f,    0.00f),
            (6.02f, 0.00f,  6.02f,    0.00f, -135.00f,    0.00f),
            (8.00f, 0.00f,  5.20f,    0.00f,  -90.00f,    0.00f),
            (9.98f, 0.00f,  6.02f,    0.00f,  -45.00f,    0.00f),
        };

        public static void ClearMeshCache()
        {
            BaseMeshCache.Clear();
        }

        public override void Initialize(ICoreAPI api)
        {
            base.Initialize(api);

            if (api is ICoreClientAPI capi)
            {
                EnsureBaseMesh(capi, ItemCode);
            }
        }

        public override void ToTreeAttributes(ITreeAttribute tree)
        {
            base.ToTreeAttributes(tree);
            tree.SetString("itemCode", ItemCode);
            tree.SetInt("count", Count);
        }

        public override void FromTreeAttributes(ITreeAttribute tree, IWorldAccessor worldAccessForResolve)
        {
            base.FromTreeAttributes(tree, worldAccessForResolve);
            ItemCode = tree.GetString("itemCode", GrassPilesModSystem.DefaultGrassCode);
            Count = tree.GetInt("count", 1);

            if (Api is ICoreClientAPI capi)
            {
                EnsureBaseMesh(capi, ItemCode);
                Api.World.BlockAccessor.MarkBlockDirty(Pos);
            }
        }

        private static MeshData EnsureBaseMesh(ICoreClientAPI capi, string itemCode)
        {
            if (string.IsNullOrEmpty(itemCode)) return null;
            if (BaseMeshCache.TryGetValue(itemCode, out MeshData cached)) return cached;

            Item grassItem = GrassPilesModSystem.GetGrassItem(capi.World, itemCode);
            if (grassItem?.Shape?.Base == null) return null;

            AssetLocation shapeLoc = grassItem.Shape.Base.Clone().WithPathPrefixOnce("shapes/").WithPathAppendixOnce(".json");
            Shape shape = capi.Assets.TryGet(shapeLoc)?.ToObject<Shape>();
            if (shape == null) return null;

            var texSource = new ShapeTextureSource(capi, shape, shapeLoc.ToString());
            if (grassItem.Textures != null)
            {
                foreach (var val in grassItem.Textures)
                {
                    texSource.textures[val.Key] = val.Value;
                }
            }

            capi.Tesselator.TesselateShape("grasspile-" + itemCode, shape, out MeshData baseMesh, texSource);
            if (baseMesh != null && baseMesh.xyz != null && baseMesh.VerticesCount > 0)
            {
                float minX = float.MaxValue, maxX = float.MinValue;
                float minY = float.MaxValue;
                float minZ = float.MaxValue, maxZ = float.MinValue;

                for (int v = 0; v < baseMesh.VerticesCount; v++)
                {
                    float vx = baseMesh.xyz[v * 3];
                    float vy = baseMesh.xyz[v * 3 + 1];
                    float vz = baseMesh.xyz[v * 3 + 2];
                    if (vx < minX) minX = vx;
                    if (vx > maxX) maxX = vx;
                    if (vy < minY) minY = vy;
                    if (vz < minZ) minZ = vz;
                    if (vz > maxZ) maxZ = vz;
                }

                float cx = (minX + maxX) * 0.5f;
                float cz = (minZ + maxZ) * 0.5f;
                baseMesh.Translate(0.5f - cx, -minY, 0.5f - cz);

                BaseMeshCache[itemCode] = baseMesh;
            }

            return baseMesh;
        }

        public override bool OnTesselation(ITerrainMeshPool mesher, ITesselatorAPI tessThreadTesselator)
        {
            ICoreClientAPI capi = Api as ICoreClientAPI;
            if (capi == null) return true;

            if (!BaseMeshCache.TryGetValue(ItemCode, out MeshData baseMesh))
            {
                string code = ItemCode;
                BlockPos pos = Pos.Copy();
                capi.Event.EnqueueMainThreadTask(() =>
                {
                    if (EnsureBaseMesh(capi, code) != null)
                    {
                        capi.World.BlockAccessor.MarkBlockDirty(pos);
                    }
                }, "grasspiles-genmesh");
                return true;
            }

            int renderCount = GameMath.Clamp(Count, 0, MaxCount);
            for (int i = 0; i < renderCount; i++)
            {
                int layer = i / ItemsPerLayer;
                int slotIdx = i % ItemsPerLayer;

                var (px, py, pz, rx, ry, rz) = LayerSlots[slotIdx];
                float dx = (px / 16f) - 0.5f;
                float dy = (py / 16f) + (layer * LayerHeight);
                float dz = (pz / 16f) - 0.5f;
                float layerRotY = (layer * 90f) * GameMath.DEG2RAD;

                MeshData piece = baseMesh.Clone()
                    .Rotate(CenterOrigin, 0f, 0f, rz * GameMath.DEG2RAD)
                    .Rotate(CenterOrigin, 0f, ry * GameMath.DEG2RAD, 0f)
                    .Rotate(CenterOrigin, rx * GameMath.DEG2RAD, 0f, 0f)
                    .Translate(dx, dy, dz)
                    .Rotate(CenterOrigin, 0f, layerRotY, 0f);

                mesher.AddMeshData(piece);
            }

            return true;
        }
    }
}