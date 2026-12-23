/** Distance between a marker and its card, clear of the rings around it. */
const GAP_PX = 84;
const MARGIN_PX = 8;

interface Point {
  x: number;
  y: number;
}
interface Size {
  width: number;
  height: number;
}

/**
 * Where a marker's card goes: below the marker, or above it when there is no
 * room, and always inside the view. `end` is where the line from the marker
 * meets the card.
 */
export function placeCallout(marker: Point, card: Size, view: Size) {
  const below = marker.y + GAP_PX + card.height + MARGIN_PX <= view.height;
  const clamp = (value: number, max: number) => Math.max(MARGIN_PX, Math.min(max, value));
  const left = clamp(marker.x - card.width / 2, view.width - card.width - MARGIN_PX);
  const top = clamp(
    below ? marker.y + GAP_PX : marker.y - GAP_PX - card.height,
    view.height - card.height - MARGIN_PX,
  );
  return {
    left,
    top,
    end: {
      x: Math.max(left, Math.min(left + card.width, marker.x)),
      y: below ? top : top + card.height,
    },
  };
}
