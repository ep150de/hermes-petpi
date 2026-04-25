# Hermes Pet Sprite Design Specifications

## Overview

Transform the Kirby-style blob into a **Hermes messenger** — winged, with a messenger cap (petasos), carrying a small scroll or tablet. Color scheme inspired by Hermes mythology and the brand:

- **Primary:** Gold/amber (#C88232 → RGB(200, 130, 50))
- **Accent:** Cyan/blue (#0096FF → RGB(0, 150, 255))
- **Highlight:** White/silver
- **Outline:** Dark gold/bronze (#8B5A2B)

## Sprite Grid

Same 30×30 logical grid (8px blocks → 240×240 physical pixels) as openclaw.

### Character Layout

```
          Row 0-4  : Wings (left & right, spread or folded)
          Row 5-6  : Head (petasos hat)
          Row 7-9  : Face (eyes, cheeks)
          Row 10-15 : Body (torso with small scroll/tabula)
          Row 16-21 : Lower body / feet (winged sandals visible?)
          Row 22-29 : Ground shadow (optional, for bobbing effect)
```

## State Animations

All states built from base sprite + overlay modifications:

### 1. IDLE — "Waiting"
- **Pose:** Wings folded at sides, standing relaxed
- **Eyes:** Open, soft blink every 4s
- **Mouth:** Small closed smile
- **Bob:** Gentle 0→4 pixel breathing bob (cycle: 16 frames)
- **Colors:** Primary gold, accent cyan on hat stripe

### 2. LISTENING — "Attentive"
- **Pose:** Wings slightly raised, body leans forward
- **Eyes:** Wide open, pupils dilated
- **Mouth:** Small 'o' shape
- **Bob:** Minimal bob (focus posture)
- **Colors:** Slightly brighter accent glow

### 3. THINKING — "Processing"
- **Pose:** Wings folded, one hand to chin (if we add arms)
- **Eyes:** Look up-left ↔ up-right alternating (think1/think2 frames)
- **Mouth:** Closed, pursed
- **Bob:** Still
- **Overlay:** Optional small pulsing 'thought bubble' icon in corner
- **Colors:** Yellow accent bar (like openclaw)

### 4. TALKING — "Speaking"
- **Pose:** Wings gently fluttering
- **Eyes:** Open, following speech rhythm
- **Mouth:** 4 shapes synced to RMS audio:
  - talk0: closed (rest)
  - talk1: small open
  - talk2: medium open
  - talk3: wide open
- **Bob:** Slight bob with each word
- **Subtitle:** Current sentence fragment shown below sprite

### 5. DONE/HAPPY — "Response complete"
- **Pose:** Wings spread in a 'V'
- **Eyes:** Happy arcs (closed ^ ^)
- **Mouth:** Big smile
- **Bob:** Gentle happy bob
- **Colors:** Brighter primary, green accent for "done" state

### 6. BLINK (overlay)
- All states except listening and happy get a blink frame
- Close eyes with horizontal lines, then reopen

## Pixel Color Palette

```python
# Primary gold/amber (Hermes caduceus color)
C_PRIMARY   = (200, 130, 50)    # Body, wings
C_PRIMARY_D = (140, 90, 35)     # Outline/darker areas
C_PRIMARY_L = (255, 190, 120)   # Highlight

# Accent cyan (hermes-brand)
C_ACCENT    = (0, 150, 255)     # Hat stripe, details
C_ACCENT_D  = (0, 100, 200)

# Neutrals
C_WHITE     = (255, 255, 255)   # Eyes, teeth
C_BLACK     = (0, 0, 0)         # Pupils, outlines
C_SKIN      = (255, 200, 180)   # Face/hands if needed

# Special
C_CHEEK     = (255, 100, 100)   # Rosy cheeks (optional)
C_MOUTH_INT = (180, 50, 50)     # Inside mouth
```

## Sprite Construction Functions

Following openclaw's pattern:

- `_sprite_body(draw)` — main body + wings
- `_sprite_hat(draw)` — petasos (winged messenger cap)
- `_sprite_eyes_open()` — normal eyes
- `_sprite_eyes_think()` — looking up-left / up-right
- `_sprite_eyes_happy()` — closed arcs
- `_sprite_eyes_blink()` — horizontal lines
- `_sprite_mouth_*()` — closed, small, open, wide
- `_sprite_accessory()` — small scroll/tabula held in "hand"

## Anthropomorphism Scale

Keep it simple and cute:
- No arms needed (Kirby-style blob with wings is enough)
- Wings replace arm movement (flutter for talking, spread for happy)
- Facial expressions convey everything
- Optional: tiny scroll tucked under wing or behind body

## Implementation Notes

1. Reuse `_SPX = 8` (8px blocks) for consistency with openclaw
2. Draw order: body → hat → eyes → mouth → highlights (z-index from back to front)
3. Wing pixels should be semi-transparent in thinking/idle (lower opacity)
4. Wingtips glow with accent color when listening or thinking
5. Keep outline contrast high for tiny 240×240 readability

## State-to-Sprite Mapping

```python
SPRITE_MAP = {
    "idle":       _make_sprite(_eyes_open, _mouth_smile, _hat_normal, _wings_folded),
    "listen":     _make_sprite(_eyes_wide, _mouth_small, _hat_normal, _wings_raised),
    "think1":     _make_sprite(_eyes_up_left, _mouth_closed, _hat_normal, _wings_folded),
    "think2":     _make_sprite(_eyes_up_right, _mouth_closed, _hat_normal, _wings_folded),
    "talk0":      _make_sprite(_eyes_open, _mouth_closed, _hat_normal, _wings_flutter1),
    "talk1":      _make_sprite(_eyes_open, _mouth_small, _hat_normal, _wings_flutter2),
    "talk2":      _make_sprite(_eyes_open, _mouth_open, _hat_normal, _wings_flutter3),
    "talk3":      _make_sprite(_eyes_open, _mouth_wide, _hat_normal, _wings_flutter4),
    "happy":      _make_sprite(_eyes_happy, _mouth_smile, _hat_normal, _wings_spread),
}
# Each gets a blink variant via _apply_blink()
```

## Alternative: Keep Kirby, Re-skin

If designing a new sprite is too heavy, we can simply recolor the existing Kirby:

- Body: pink → gold (C_PRIMARY)
- Cheeks: pink → cyan (C_ACCENT)
- Accent bar colors: update `_ACCENT_COLORS` dict

This gives us a working hermes-petpi in hours, not days. The pet theme system allows both approaches.

## Recommendation

**Start with recolored Kirby** for MVP, then iteratively design a winged sprite. The recoloring is just a few RGB value changes and users can immediately have a working Hermes companion. Sprite design can be a later enhancement.
