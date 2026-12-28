# encoding: utf-8
# Anchor Arranger: places the selected anchors a set distance from the glyph's edge, from where they are,
# or from a point you select, with four arrows. Raw AppKit (rawui.py), so Glyphs 3 and 4 run the same code.
import objc
from GlyphsApp import *
from GlyphsApp.plugins import *
import AppKit
import re
from Foundation import NSPoint
from AppKit import NSImage  # Glyphs 4: GlyphsApp no longer re-exports AppKit names
import os, sys, importlib.util

# rawui.py sits next to this file. It is loaded by its path under a name of its own, so another plugin's
# module with the same name can never be picked up instead, and sys.path is left alone.
_here = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("AnchorArranger_rawui", os.path.join(_here, "rawui.py"))
rawui = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rawui)
Button, EditText, TextBox, ImageView, Popover, Group = (rawui.Button, rawui.EditText, rawui.TextBox,
                                                        rawui.ImageView, rawui.Popover, rawui.Group)
K = rawui.K

defaultMarginDigit = 62


def toInt(value, default):
    # a stored value may be a number, a string, or something broken: never let it stop the panel
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def readSetting(key, default):
    # Glyphs builds the palette at launch, before any font is open: Glyphs.font is None then.
    font = Glyphs.font
    if font is None:
        return default
    value = font.userData[key]
    if value is None:
        return default
    return value


def writeSetting(key, value):
    font = Glyphs.font
    if font is not None:
        font.userData[key] = value


LOGO = ("M1080.11,640.45C964.74,89.79,611.7-71.41,372.02,27.28,220.73,89.57-54.39,351.59,9.44,922.21"
        "c21.4,191.33,662.13,192.53,662.13,192.53-4.7,32.87-291.15,220.7-638.65,253.58-53.03,5.02,396.61,438.33,512.67,404,"
        "360.5-106.63,667.84-495.53,534.52-1131.87")


def logoIcon(h=18):
    # his mark, from its SVG path (M, C and c only), as a template image so macOS colours it
    nums = lambda t: [float(v) for v in re.findall(r"-?\d*\.?\d+", t)]
    parts = re.findall(r"([MCc])([^MCc]*)", LOGO)
    vw, vh = 1111.86, 1774.25
    k = h / vh; w = vw * k

    def draw(rect):
        path = AppKit.NSBezierPath.bezierPath()
        P = lambda x, y: (x * k, h - y * k)
        cx = cy = 0
        for cmd, t in parts:
            v = nums(t)
            if cmd == "M":
                cx, cy = v[0], v[1]; path.moveToPoint_(P(cx, cy))
            else:
                for i in range(0, len(v) - 5, 6):
                    a = v[i:i + 6]
                    if cmd == "c": a = [a[0] + cx, a[1] + cy, a[2] + cx, a[3] + cy, a[4] + cx, a[5] + cy]
                    path.curveToPoint_controlPoint1_controlPoint2_(P(a[4], a[5]), P(a[0], a[1]), P(a[2], a[3]))
                    cx, cy = a[4], a[5]
        path.closePath()
        AppKit.NSColor.blackColor().set()
        path.fill()
        return True
    img = AppKit.NSImage.imageWithSize_flipped_drawingHandler_((w, h), False, draw)
    img.setTemplate_(True)
    return img


class AnchorArranger(PalettePlugin):
    @objc.python_method
    def GetarrangeType(self):
        v = toInt(readSetting('arrangeType', 0), 0)
        return v if v in (0, 1, 2) else 0

    @objc.python_method
    def GetSide(self, key):
        # the four distances live in the font; left and right fall back to the old single side value
        if key in ("TopMargin", "BottomMargin"):
            return toInt(readSetting(key, defaultMarginDigit), defaultMarginDigit)
        side = toInt(readSetting('SideMargin', defaultMarginDigit), defaultMarginDigit)
        return toInt(readSetting(key, side), side)

    @objc.python_method
    def editSide(self, sender, key):
        value = sender.get() or ''
        if re.match('^-?[0-9]+(\\.[0-9]+)?$', value.strip()):
            writeSetting(key, int(float(value)))

    @objc.python_method
    def plate(self, posSize, fill, radius):
        # a flat rounded shape behind a control: solid system colours, so it follows light and dark by itself
        return rawui.Box(posSize, fill, radius)

    def settings(self):
        self.name = "Anchor Arranger"
        # Glyphs' own palettes: small system controls, 11 pt system text, system colours only, so the panel
        # follows the app, light and dark, and the accent colour the designer picked in macOS.
        m, sib, t, G = 10, 6, 4, 8              # panel edge, between siblings, hint under its control, before the arrows
        H, HT = 20, 14                          # small control height, hint line
        Q = 150                                 # the four-way pad (his idea): cut in four by its diagonals, full width
        y1 = m; yh = y1 + H + t; padY = yh + HT + G
        width, height = 236, padY + Q + m
        C = AppKit.NSColor
        ink = rawui.color("labelColor", "textColor")
        pill = rawui.color("controlBackgroundColor", "textBackgroundColor")
        small = AppKit.NSFont.systemFontOfSize_(AppKit.NSFont.smallSystemFontSize())
        self.w = type("Panel", (), {})()
        g = self.w.group = Group((0, 0, width, height))

        # ---- the logo, the Edge / Nudge / Point switch (a system segmented control), and the system help button
        g.logo = ImageView((m - 1, y1, 12, H))
        g.logo.setImage(imageObject=logoIcon(17))
        rawui.tint(g.logo.getNSImageView(), ink)
        g.logoLink = rawui.LinkButton((m - 1, y1, 12, H), "https://www.instagram.com/wsim/")   # his Instagram
        g.logoLink.getNSButton().setToolTip_("@wsim on Instagram")
        HB = 21                                 # the system help button's own size
        sx = m + 12 + sib
        self.modeNames = ("Edge", "Nudge", "Point")
        g.mode = rawui.Segmented((sx, y1, width - sx - m - HB - sib, H), self.modeNames, callback=lambda s: self.setMode(s.get()))
        g.help = rawui.HelpButton((-(m + HB), y1 - 1, HB, HB), callback=self.showHelp)
        g.help.getNSButton().setToolTip_("How it works")
        g.modeHint = TextBox((m, yh, -m, HT), "", sizeStyle="small")
        g.mode.getNSView().setAutoresizingMask_(2); g.help.getNSView().setAutoresizingMask_(1)
        g.modeHint.getNSView().setAutoresizingMask_(2)
        g.modeHint.getNSTextField().setTextColor_(rawui.color("secondaryLabelColor", "disabledControlTextColor"))

        # ---- the square: each quarter is the arrow for its side, with its own distance inside
        qx, QW = m, width - 2 * m
        g.pad = rawui.Quad((qx, padY, QW, Q), self.moveAnchors, pill,
                           rawui.color("unemphasizedSelectedContentBackgroundColor", "selectedControlColor"),
                           rawui.color("separatorColor", "gridColor"), ink, radius=12, arrowInset=14,
                           innerFill=rawui.color("windowBackgroundColor", "controlColor"), innerDiameter=84, focusCallback=self.focusField)
        # a circle inside the box (his idea): the outer ring is the four arrows, the circle holds the four numbers
        g.pad.getNSView().setToolTip_("Click a side: the selected anchors go there")
        # the numbers sit near the centre and the arrows out at the edges, so a click at a side never lands in a number
        FH, FW = 16, 30                         # an 11 pt field
        cw, c = QW / 2, Q / 2
        r = 24                                  # each number at the middle of its quarter of the circle: same distance from the centre
        spots = (("up", cw - FW / 2, c - r - FH / 2, "TopMargin"), ("down", cw - FW / 2, c + r - FH / 2, "BottomMargin"),
                 ("left", cw - r - FW / 2, c - FH / 2, "LeftMargin"), ("right", cw + r - FW / 2, c - FH / 2, "RightMargin"))
        stick = {"up": 1 | 4, "down": 1 | 4, "left": 1 | 4, "right": 1 | 4}   # they keep to the centre when it widens
        for direction, fx, fy, key in spots:
            field = EditText((qx + fx, padY + fy, FW, FH), str(self.GetSide(key)), callback=lambda s, k=key: self.editSide(s, k))
            tf = field.getNSTextField()
            tf.setBordered_(False); tf.setBezeled_(False); tf.setDrawsBackground_(False); tf.setFont_(small)
            tf.setTextColor_(ink)
            tf.setFocusRingType_(K("NSFocusRingTypeNone", None, 1)); tf.setAlignment_(rawui.CENTER)
            tf.setToolTip_("Distance in units. Arrow up / down: 1, with Shift: 10")
            tf.setAutoresizingMask_(stick[direction])
            setattr(g, direction + "Text", field)

        # ---- the message: a plain card over the middle of the pad, pointing at nothing, gone after a moment or a click
        MW, MH = QW, 40                        # the full width of the pad, so no arrow tip peeks out at its ends
        mx, my = qx + (QW - MW) / 2, padY + (Q - MH) / 2
        g.msgPlate = self.plate((mx, my, MW, MH), rawui.color("windowBackgroundColor", "controlColor"), 8)
        b = g.msgPlate.getNSBox(); b.setBorderWidth_(1); b.setBorderColor_(rawui.color("separatorColor", "gridColor"))
        g.msgText = TextBox((mx + 8, my + (MH - 16) / 2, MW - 16, 16), "", alignment="center")
        g.msgText.getNSTextField().setFont_(small); g.msgText.getNSTextField().setTextColor_(ink)
        for v in (g.msgPlate, g.msgText):
            v.getNSView().setHidden_(True); v.getNSView().setAutoresizingMask_(1 | 4)

        self.setMode(self.GetarrangeType(), save=False)
        self.dialog = g.getNSView()
        self.dialog.setAutoresizingMask_(2)      # the panel takes the sidebar's width

    @objc.python_method
    def focusField(self, direction):
        # a click anywhere in a quarter of the circle starts typing in that quarter's number, all of it selected
        tf = getattr(self.w.group, direction + "Text").getNSTextField()
        win = tf.window()
        if win is not None and win.makeFirstResponder_(tf):
            tf.selectText_(None)

    @objc.python_method
    def refreshFields(self):
        # the values live in each font: show the current font's values
        g = self.w.group
        for direction, key in (("up", "TopMargin"), ("down", "BottomMargin"), ("left", "LeftMargin"), ("right", "RightMargin")):
            getattr(g, direction + "Text").set(str(self.GetSide(key)))
        self.setMode(self.GetarrangeType(), save=False)

    @objc.python_method
    def showHelp(self, sender):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "how-it-works.gif")
        image = NSImage.alloc().initWithContentsOfFile_(path)
        if image is None:
            self.popoverView("The how-it-works motion is missing.", self.w.group.help); return
        w, h = 310, 254                         # the motion is 434 x 356: same shape, smaller
        self.helpPop = Popover((w + 16, h + 16))
        self.helpPop.motion = ImageView((8, 8, w, h))
        view = self.helpPop.motion.getNSImageView()
        view.setImageScaling_(K("NSImageScaleProportionallyUpOrDown", None, 3))
        view.setAnimates_(True)
        view.setImage_(image)
        self.helpPop.open(parentView=self.w.group.help, preferredEdge='left')

    @objc.python_method
    def setMode(self, i, save=True):
        i = int(i) if int(i) in (0, 1, 2) else 0
        self.mode = i
        if save: writeSetting('arrangeType', i)
        g = self.w.group
        g.mode.set(i)
        g.modeHint.set(("Arrows: from the glyph's edge.", "Arrows: from where the anchor is.", "Arrows: from your point.")[i])

    @objc.python_method
    def moveAnchors(self, direction):
        # one rule for all four arrows and all three modes:
        #   Edge  = the distance from the glyph's outer edge on that side
        #   Nudge = the distance from where the anchor is now
        #   Point = the distance from the point(s) selected with the anchor
        self.restoreHint_(None)
        font = Glyphs.font
        if font is None or not font.selectedLayers:
            self.say('Select a glyph first.'); return
        layer = font.selectedLayers[0]
        anchors = [a for a in layer.anchors if a.selected]
        if not anchors:
            self.say('Select an anchor first.'); return
        mode = self.GetarrangeType()
        vertical = direction in ("up", "down")
        sign = 1 if direction in ("up", "right") else -1
        d = self.GetSide({"up": "TopMargin", "down": "BottomMargin", "left": "LeftMargin", "right": "RightMargin"}[direction])
        ref = None
        if mode == 2:
            nodes = [n for p in layer.paths for n in p.nodes if n.selected]
            if not nodes:
                self.say('Also select a point (Shift-click).'); return
            vals = [n.position.y if vertical else n.position.x for n in nodes]
            ref = max(vals) if sign > 0 else min(vals)
        elif mode == 0:
            b = layer.bounds
            if b is None or (b.size.width <= 0 and b.size.height <= 0):
                self.say('This glyph has no outline.'); return
            lo, size = (b.origin.y, b.size.height) if vertical else (b.origin.x, b.size.width)
            ref = lo + size if sign > 0 else lo
        glyph = layer.parent
        if glyph is not None: glyph.beginUndo()
        try:
            for a in anchors:
                x, y = a.position.x, a.position.y
                v = (y if vertical else x) + sign * d if mode == 1 else ref + sign * d
                a.position = NSPoint(x, v) if vertical else NSPoint(v, y)
        finally:
            if glyph is not None: glyph.endUndo()

    @objc.python_method
    def start(self):
        Glyphs.addCallback(self.update, UPDATEINTERFACE)

    def __del__(self):                      # plain: older PyObjC cannot call a python_method __del__
        try:
            Glyphs.removeCallback(self.update)
        except Exception:
            pass

    @objc.python_method
    def update(self, sender):
        # another font in front: show its distances and mode (any interface change; cheap when the font is the same)
        try:
            if getattr(self, "_font", None) is not Glyphs.font and getattr(self, "w", None) is not None:
                self._font = Glyphs.font
                self.refreshFields()
        except Exception:
            pass

    @objc.python_method
    def say(self, text):
        # the message shows on a card over the pad: it points at nothing, so no arrow looks like the cause
        g = self.w.group
        g.msgText.set(text)
        for v in (g.msgPlate, g.msgText): v.getNSView().setHidden_(False)
        if hasattr(self, "performSelector_withObject_afterDelay_"):      # the plugin is an NSObject in Glyphs
            AppKit.NSObject.cancelPreviousPerformRequestsWithTarget_selector_object_(self, "restoreHint:", None)
            self.performSelector_withObject_afterDelay_("restoreHint:", None, 2.5)

    def restoreHint_(self, sender):
        g = self.w.group
        for v in (g.msgPlate, g.msgText): v.getNSView().setHidden_(True)

    @objc.python_method
    def popoverView(self, text, objectToShow):
        self.pop = Popover((200, 80))
        self.pop.text = TextBox((10, 10, -10, -10), text)
        self.pop.open(parentView=objectToShow, preferredEdge='left')
