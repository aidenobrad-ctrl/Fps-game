using UnityEngine;

namespace Recoil.Client.Settings
{
    /// <summary>The crosshair drawn in a sniper scope (or any full scope), chosen in Settings, Sights.</summary>
    public enum ScopeReticle : byte
    {
        /// <summary>Thick posts from the edge that narrow to fine crosshairs at the middle, and a lit dot.</summary>
        Duplex,
        /// <summary>Fine crosshairs with a dot every few hundredths of the view along them, for judging distance.</summary>
        MilDot,
        /// <summary>Just fine crosshairs and a small lit dot: nothing else in the way.</summary>
        FineCross,
        /// <summary>A lit chevron whose tip is the aim, over a line with range marks below it.</summary>
        Chevron,
        /// <summary>A ring round a lit dot, for quick shots close in.</summary>
        Ring,
    }

    /// <summary>The colour of a scope's lines and posts.</summary>
    public enum ReticleInk : byte { Black, White, Red, Green }

    /// <summary>The colour of what lights up: a scope's centre, a red dot, a holo sight.</summary>
    public enum GlowColour : byte { Red, Green, Cyan, Yellow, Pink, White }

    /// <summary>The dots on a pistol's sights.</summary>
    public enum SightDots : byte
    {
        /// <summary>An orange front dot between two green rear ones: the front one, the aim, stands out.</summary>
        OrangeFront,
        Green,
        Yellow,
        White,
        Red,
        /// <summary>Plain black sights.</summary>
        Off,
    }

    /// <summary>How far a scope zooms, against how far the weapon's own scope does.</summary>
    public enum ScopeZoom : byte { Wide, Normal, Close }

    /// <summary>What each sight choice looks like.</summary>
    public static class SightLook
    {
        public static readonly string[] ReticleNames = { "Duplex", "Mil-dot", "Fine cross", "Chevron", "Ring" };
        public static readonly string[] InkNames = { "Black", "White", "Red", "Green" };
        public static readonly string[] GlowNames = { "Red", "Green", "Cyan", "Yellow", "Pink", "White" };
        public static readonly string[] DotNames = { "Orange front, green rear", "Green", "Yellow", "White", "Red", "Off (plain black)" };
        public static readonly string[] ZoomNames = { "Wide (less zoom)", "Normal", "Close (more zoom)" };

        public static Color Ink(ReticleInk ink)
        {
            switch (ink)
            {
                case ReticleInk.White: return new Color(0.94f, 0.95f, 0.96f);
                case ReticleInk.Red: return new Color(0.95f, 0.16f, 0.12f);
                case ReticleInk.Green: return new Color(0.25f, 0.95f, 0.35f);
                default: return new Color(0.02f, 0.02f, 0.025f);
            }
        }

        public static Color Glow(GlowColour glow)
        {
            switch (glow)
            {
                case GlowColour.Green: return new Color(0.3f, 1f, 0.35f);
                case GlowColour.Cyan: return new Color(0.2f, 0.95f, 1f);
                case GlowColour.Yellow: return new Color(1f, 0.92f, 0.2f);
                case GlowColour.Pink: return new Color(1f, 0.35f, 0.75f);
                case GlowColour.White: return new Color(1f, 1f, 1f);
                default: return new Color(1f, 0.2f, 0.15f);
            }
        }

        /// <summary>The front dot's colour; null for no dots.</summary>
        public static Color? FrontDot(SightDots dots)
        {
            switch (dots)
            {
                case SightDots.OrangeFront: return new Color(1f, 0.55f, 0.1f);
                case SightDots.Off: return null;
                default: return RearDot(dots);
            }
        }

        /// <summary>The rear dots' colour; null for no dots.</summary>
        public static Color? RearDot(SightDots dots)
        {
            switch (dots)
            {
                case SightDots.Yellow: return new Color(1f, 0.92f, 0.2f);
                case SightDots.White: return new Color(1f, 1f, 1f);
                case SightDots.Red: return new Color(1f, 0.2f, 0.15f);
                case SightDots.Off: return null;
                default: return new Color(0.35f, 1f, 0.45f);
            }
        }

        /// <summary>How much more (or less) a scope zooms than its own setting.</summary>
        public static float ZoomFactor(ScopeZoom zoom) => zoom == ScopeZoom.Wide ? 0.6f : zoom == ScopeZoom.Close ? 1.5f : 1f;
    }
}
