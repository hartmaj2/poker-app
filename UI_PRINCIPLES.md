# UI principles

## Design

- Keep the interface clean, minimal, and consistent in spacing, typography, and terminology.
- Prioritize readable chip amounts and the next available action.
- Use short labels; add instructions only when needed to complete the current task.
- Reuse existing components and styles. Avoid decorative graphics, gradients, and animation.
- Use system fonts, tabular numerals, thousands separators, and generous touch targets.
- Provide strong contrast, visible keyboard focus, and accessible control names.
- Keep normal phone play on one screen in portrait and landscape, including safe areas.
- Fit long names and amounts without clipping, overlap, or hidden controls.
- Make connection, pending, disabled, and error states clear; confirm consequential actions.

## Current conventions

- Phones: dark background; large white Stack and blue Bet; smaller amber Committed above the divider.
- Keep Fold / Check or Call in the top row and Bet or Raise / All-in in the bottom row.
- Preserve button positions when actions are unavailable. Check/Call is green, Bet/Raise blue, Fold/All-in red.
- Show only the player's information, except data needed for dealer settlement and payout summaries.
- Dealer instructions show one task at a time and can be dismissed and reopened.
- Host: light background, prominent total pot and readable seats; highlight the acting seat.
- Host seats show dark Stack, blue Bet, and amber Committed, using darker colors for the light background.
- Join QR, History, and Settings use closed-by-default sidebars that preserve the main layout width.
- Dismissible overlays support close controls, Escape, outside click, and focus restoration.

Validate relevant viewports and browser behavior using [TESTING.md](TESTING.md).
