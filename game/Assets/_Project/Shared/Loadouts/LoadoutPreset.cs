using UnityEngine;
using Recoil.Shared.Weapons;

namespace Recoil.Shared.Loadouts
{
    /// <summary>
    /// A ready-made loadout that ships with the game. Players can use one as it is, or copy
    /// it as the starting point for their own. Built from asset references so it can be put
    /// together by dragging in the Inspector.
    /// </summary>
    [CreateAssetMenu(menuName = "Recoil/Loadout Preset", fileName = "LDT_New")]
    public sealed class LoadoutPreset : ScriptableObject
    {
        [Tooltip("Stable id. Never change it once shipped: saves remember which preset was equipped.")]
        public string presetId = "preset_id";
        public string displayName = "New Preset";
        [TextArea] public string description = "";

        [Header("Weapons")]
        public WeaponDefinition primary;
        public AttachmentDefinition[] primaryAttachments = new AttachmentDefinition[0];
        public WeaponDefinition secondary;
        public AttachmentDefinition[] secondaryAttachments = new AttachmentDefinition[0];
        public WeaponDefinition melee;

        [Header("Equipment")]
        public UtilityDefinition utility;
        public PerkSetDefinition perkSet;
        [Tooltip("Layers of armor on each part of the body, 0 to 3. Players wear only what their level has unlocked, so presets keep to the first layer of the chest.")]
        public ArmorData armor = new ArmorData { chest = 1 };

        /// <summary>The preset in its stored form.</summary>
        public LoadoutData ToData()
        {
            return new LoadoutData
            {
                id = presetId,
                name = displayName,
                primary = BuildData(primary, primaryAttachments),
                secondary = BuildData(secondary, secondaryAttachments),
                melee = BuildData(melee, null),
                utility = utility != null ? utility.utilityId : "",
                perkSet = perkSet != null ? perkSet.perkSetId : "",
                armor = ArmorData.Clean(armor),
            };
        }

        static WeaponBuildData BuildData(WeaponDefinition weapon, AttachmentDefinition[] attachments)
        {
            var data = new WeaponBuildData { weaponId = weapon != null ? weapon.weaponId : "" };
            if (attachments == null) return data;

            data.attachments = new string[attachments.Length];
            for (int i = 0; i < attachments.Length; i++)
                data.attachments[i] = attachments[i] != null ? attachments[i].attachmentId : "";
            return data;
        }
    }
}
