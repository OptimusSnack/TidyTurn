# TidyTurn design notes

The weekend view pairs a checklist with each person's remaining must-do time. The progress bar uses the completed count divided by the total required count. The catalog is a separate editing surface with a staged save. The same dialog handles direct weekend additions.

## Design references

- [BoardUI](https://www.boardui.com/) informed the search, filter and sort controls above the compact catalog.
- [Kobra](https://kobra.systems/components/checkbox) and [Bencho](https://bencho.dev/) informed the checked state and small press feedback.
- [Transitions](https://transitions.dev/) and [beUI](https://beui.dev/) informed the short panel and dialog entrances. CSS and the browser animation API cover these interactions with reduced motion support.

The app includes no third-party component or animation runtime. DM Sans and Fraunces are locally served variable Latin fonts from Fontsource. Their SIL Open Font Licenses are in `web/fonts`.

## Illustration

The built-in image generator produced the transparent illustration in `web/weekend.webp`. It was encoded as WebP for local delivery.

### Final prompt

Create a very wide horizontal spot illustration, transparent background, for a boutique weekend chore planner. It will sit on the right of a warm ivory page header. Illustration only. A charming tidy living room vignette: a cozy low and wide lilac lavender upholstered sofa with chunky rounded arms, a butter yellow striped pillow, one small orange tabby cat fast asleep curled up on the seat with its tail draping over the edge, a soft cream throw with a purple checked pattern hanging over the right arm. To the left a tall leafy sage green houseplant in a warm terracotta pot and an angled wood broom leaning on the sofa. To the right a small midcentury wood side table with a golden yellow pleated table lamp and two stacked books, and on the floor a mint cleaning caddy containing a spray bottle and cloth. Underneath a very flat pale peach oval rug. A few handdrawn little four-point golden glints sparkle in the open air around the couch. Stylish independent editorial cartoon, gently irregular dark aubergine outlines with just a little wobble and expressive interior lines, subtle colored-pencil grain on warm flat pastel colors, confident graphic shapes, minimalist and very legible even small. Lovely and playful yet sophisticated. Front view. The composition should be much wider than it is tall, roughly 2.9:1. One coherent centered scene floating in transparency. All objects fully visible with a very narrow clear margin. No wall, no backdrop, no frame, no lettering, no text, no border, no white sticker outline, no people, no gradient, no photorealism.
