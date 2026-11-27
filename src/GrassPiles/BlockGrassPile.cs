using System;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace GrassPiles
{
    public class BlockGrassPile : Block
    {
        // 8 hitbox steps x 16 items each = 1.0 full building block at 128 items
        private static readonly Cuboidf[][] LayerBoxes =
        {
            new[] { new Cuboidf(0f, 0f, 0f, 1f, 0.125f, 1f) }, // 1-16
            new[] { new Cuboidf(0f, 0f, 0f, 1f, 0.250f, 1f) }, // 17-32
            new[] { new Cuboidf(0f, 0f, 0f, 1f, 0.375f, 1f) }, // 33-48
            new[] { new Cuboidf(0f, 0f, 0f, 1f, 0.500f, 1f) }, // 49-64
            new[] { new Cuboidf(0f, 0f, 0f, 1f, 0.625f, 1f) }, // 65-80
            new[] { new Cuboidf(0f, 0f, 0f, 1f, 0.750f, 1f) }, // 81-96
            new[] { new Cuboidf(0f, 0f, 0f, 1f, 0.875f, 1f) }, // 97-112
            new[] { new Cuboidf(0f, 0f, 0f, 1f, 1.000f, 1f) }, // 113-128
        };

        private Cuboidf[] GetPileBoxes(IBlockAccessor blockAccessor, BlockPos pos)
        {
            var be = blockAccessor.GetBlockEntity(pos) as BlockEntityGrassPile;
            int count = be?.Count ?? 1;
            int layerIdx = GameMath.Clamp((count - 1) / BlockEntityGrassPile.BulkQuantity, 0, LayerBoxes.Length - 1);
            return LayerBoxes[layerIdx];
        }

        public override Cuboidf[] GetCollisionBoxes(IBlockAccessor blockAccessor, BlockPos pos) => GetPileBoxes(blockAccessor, pos);
        public override Cuboidf[] GetSelectionBoxes(IBlockAccessor blockAccessor, BlockPos pos) => GetPileBoxes(blockAccessor, pos);

        public override bool CanAttachBlockAt(IBlockAccessor world, Block block, BlockPos pos, BlockFacing blockFace, Cuboidi attachmentArea = null)
        {
            if (blockFace == BlockFacing.UP)
            {
                var be = world.GetBlockEntity(pos) as BlockEntityGrassPile;
                if (be != null && be.Count >= BlockEntityGrassPile.MaxCount)
                {
                    return true;
                }
            }

            return base.CanAttachBlockAt(world, block, pos, blockFace, attachmentArea);
        }

        public override void OnNeighbourBlockChange(IWorldAccessor world, BlockPos pos, BlockPos neibpos)
        {
            base.OnNeighbourBlockChange(world, pos, neibpos);

            if (world.Side != EnumAppSide.Server) return;

            BlockPos belowPos = pos.DownCopy();
            Block belowBlock = world.BlockAccessor.GetBlock(belowPos);
            if (belowBlock.CanAttachBlockAt(world.BlockAccessor, this, belowPos, BlockFacing.UP))
            {
                return;
            }

            // Drop straight down to the lowest replaceable block
            BlockPos targetPos = pos.Copy();
            while (targetPos.Y > 0)
            {
                BlockPos nextDown = targetPos.DownCopy();
                Block nextBlock = world.BlockAccessor.GetBlock(nextDown);
                if (nextBlock.IsReplacableBy(this))
                {
                    targetPos = nextDown;
                }
                else
                {
                    break;
                }
            }

            if (targetPos.Equals(pos)) return;

            var oldBe = world.BlockAccessor.GetBlockEntity(pos) as BlockEntityGrassPile;
            string itemCode = oldBe?.ItemCode ?? GrassPilesModSystem.DefaultGrassCode;
            int count = oldBe?.Count ?? 1;

            BlockPos supportPos = targetPos.DownCopy();
            Block supportBlock = world.BlockAccessor.GetBlock(supportPos);

            world.BlockAccessor.SetBlock(0, pos);

            if (supportBlock.CanAttachBlockAt(world.BlockAccessor, this, supportPos, BlockFacing.UP))
            {
                world.BlockAccessor.SetBlock(BlockId, targetPos);
                var newBe = world.BlockAccessor.GetBlockEntity(targetPos) as BlockEntityGrassPile;
                if (newBe != null)
                {
                    newBe.ItemCode = itemCode;
                    newBe.Count = count;
                    newBe.MarkDirty(true);
                }

                world.PlaySoundAt(new AssetLocation("game:block/plant"), targetPos.X + 0.5, targetPos.Y + 0.5, targetPos.Z + 0.5, null, true, 16f);
            }
            else
            {
                Item grassItem = GrassPilesModSystem.GetGrassItem(world, itemCode);
                if (grassItem != null && count > 0)
                {
                    world.SpawnItemEntity(new ItemStack(grassItem, count), targetPos.ToVec3d().Add(0.5, 0.25, 0.5));
                }
            }
        }

        public override bool OnBlockInteractStart(IWorldAccessor world, IPlayer byPlayer, BlockSelection blockSel)
        {
            if (byPlayer == null || blockSel == null) return false;

            var be = world.BlockAccessor.GetBlockEntity(blockSel.Position) as BlockEntityGrassPile;
            if (be == null || be.Count <= 0) return false;

            if (world.Side == EnumAppSide.Client && GrassPilesModSystem.IsPhysicalCtrlDown(world.Api))
            {
                return false;
            }

            bool shiftDown = world.Side == EnumAppSide.Client
                ? GrassPilesModSystem.IsPhysicalShiftDown(world.Api)
                : byPlayer.Entity.Controls.ShiftKey;

            // Plain Right-Click (1) or Shift + Right-Click (16) without physical Ctrl -> TAKE dry grass
            int wanted = shiftDown ? BlockEntityGrassPile.BulkQuantity : 1;
            int toTake = GameMath.Min(wanted, be.Count);
            int remaining = be.Count - toTake;

            Item grassItem = GrassPilesModSystem.GetGrassItem(world, be.ItemCode);
            string itemName = GrassPilesModSystem.GetGrassName(world, be.ItemCode);

            if (world.Side == EnumAppSide.Server)
            {
                if (grassItem != null)
                {
                    ItemStack taken = new ItemStack(grassItem, toTake);
                    if (!byPlayer.InventoryManager.TryGiveItemstack(taken))
                    {
                        world.SpawnItemEntity(taken, blockSel.Position.ToVec3d().Add(0.5, 0.25, 0.5));
                    }
                }

                be.Count = remaining;
                if (be.Count <= 0)
                {
                    world.BlockAccessor.SetBlock(0, blockSel.Position);
                }
                else
                {
                    be.MarkDirty(true);
                    world.BlockAccessor.TriggerNeighbourBlockUpdate(blockSel.Position);
                }
            }

            GrassPilesModSystem.LogChat(world, $"Took {toTake} {itemName} (Remaining={remaining}/{BlockEntityGrassPile.MaxCount})");
            return true;
        }

        public override ItemStack[] GetDrops(IWorldAccessor world, BlockPos pos, IPlayer byPlayer, float dropQuantityMultiplier = 1f)
        {
            var be = world.BlockAccessor.GetBlockEntity(pos) as BlockEntityGrassPile;
            if (be != null && be.Count > 0)
            {
                Item grassItem = GrassPilesModSystem.GetGrassItem(world, be.ItemCode);
                if (grassItem != null)
                {
                    return new[] { new ItemStack(grassItem, be.Count) };
                }
            }

            return Array.Empty<ItemStack>();
        }

        public override string GetPlacedBlockInfo(IWorldAccessor world, BlockPos pos, IPlayer forPlayer)
        {
            var be = world.BlockAccessor.GetBlockEntity(pos) as BlockEntityGrassPile;
            if (be != null)
            {
                string itemName = GrassPilesModSystem.GetGrassName(world, be.ItemCode);
                return $"{itemName}: {be.Count} / {BlockEntityGrassPile.MaxCount}";
            }
            return base.GetPlacedBlockInfo(world, pos, forPlayer);
        }
    }
}