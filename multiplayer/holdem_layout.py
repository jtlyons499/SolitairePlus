"""Logical 1366x768 Hold'em layout shared by rendering and chip animations."""
# View-relative order: local player, left, upper left, upper middle, upper right, right.
SEAT_PANELS=((525,690,306,70),(24,410,218,72),(235,104,218,72),
             (574,104,218,72),(913,104,218,72),(1124,410,218,72))
# x, y, card width, height, spacing. Keep original card aspect ratio.
HOLE_CARDS=((579,550,96,134,90),(77,310,64,90,50),(288,182,64,90,50),
            (627,182,64,90,50),(966,182,64,90,50),(1177,310,64,90,50))
POSITIONS=tuple((x+36,y+h//2) for x,y,w,h in SEAT_PANELS)
BET_POINTS=((793,575),(280,430),(426,223),(765,223),(1104,223),(1056,430))
POT_POINT=(900,316)
