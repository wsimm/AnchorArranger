# The few controls Anchor Arranger needs, written straight on AppKit (no vanilla), so the plugin depends on
# nothing but macOS and runs the same in Glyphs 3 and Glyphs 4.
#
# Positions are (x, y, width, height) from the top-left of the parent. A negative x or y counts from the
# parent's right or bottom edge; a width or height of 0 or less means "up to that far from the far edge".
import objc
import AppKit
from Foundation import NSObject


def K(name, old=None, default=0):
    # an AppKit constant by its current name, its older name, or its plain value: older PyObjC builds differ
    for n in (name, old):
        if n and hasattr(AppKit, n):
            return getattr(AppKit, n)
    return default


def color(name, fallback):
    # a system colour that older macOS may not have
    C = AppKit.NSColor
    return getattr(C, name)() if hasattr(C, name) else getattr(C, fallback)()


def tint(view, c):
    # template images take the tint (macOS 10.14 and later); older macOS draws them in the default colour
    if view.respondsToSelector_("setContentTintColor:"):
        view.setContentTintColor_(c)


CENTER = K("NSTextAlignmentCenter", "NSCenterTextAlignment", 1)


def _cls(name, make):
    # PyObjC classes are global to the process: a plugin reload must reuse the class, not define it twice
    try:
        return objc.lookUpClass(name)
    except objc.nosuchclass_error:
        return make()


def _flipped():
    class AARawFlippedView(AppKit.NSView):
        def isFlipped(self):
            return True
    return AARawFlippedView


def _step(text, delta):
    # "62" -> "63"; "12°" -> "13°": the number moves, any unit after it stays
    import re
    m = re.match(r"^(\D*?)(-?\d+(?:\.\d+)?)(.*)$", text or "")   # a sign before the number (∠) stays too
    if not m:
        return None
    n = float(m.group(2)) + delta
    return m.group(1) + ("%d" % n if n == int(n) else "%g" % n) + m.group(3)


def _target():
    class AARawTarget2(NSObject):
        def fire_(self, sender):
            if self.callback is not None:
                self.callback(self.owner)

        def controlTextDidChange_(self, note):
            if self.callback is not None:
                self.callback(self.owner)

        def control_textView_doCommandBySelector_(self, control, textView, selector):
            # arrow up / down change the number by 1, with shift by 10
            step = {"moveUp:": 1, "moveDown:": -1, "moveUpAndModifySelection:": 10, "moveDownAndModifySelection:": -10,
                    "moveParagraphBackwardAndModifySelection:": 10, "moveParagraphForwardAndModifySelection:": -10}.get(str(selector))
            if step is None:
                return False
            new = _step(control.stringValue(), step)
            if new is None:
                return False
            control.setStringValue_(new)
            textView.setString_(new); textView.setSelectedRange_((len(new), 0))
            if self.callback is not None:
                self.callback(self.owner)
            return True
    return AARawTarget2


FlippedView = _cls("AARawFlippedView", _flipped)
Target = _cls("AARawTarget2", _target)


def _frame(posSize, parentSize):
    x, y, w, h = posSize
    pw, ph = parentSize
    if x < 0: x = pw + x
    if y < 0: y = ph + y
    if w <= 0: w = pw - x + w
    if h <= 0: h = ph - y + h
    return ((x, y), (w, h))


def _target_for(owner, callback):
    t = Target.alloc().init()
    t.owner = owner
    t.callback = callback
    return t


class View(object):
    """Base: holds one NSView, a posSize, and places itself when added to a Group."""
    _nsView = None

    def __init__(self, posSize):
        self._posSize = posSize

    def getNSView(self):
        return self._nsView

    def _place(self, parentSize):
        self._parentSize = parentSize
        self._nsView.setFrame_(_frame(self._posSize, parentSize))

    def setPosSize(self, posSize):
        self._posSize = posSize
        if getattr(self, "_parentSize", None) is not None:
            self._place(self._parentSize)


class Group(View):
    """A flipped view: every control assigned as an attribute becomes its subview."""

    def __init__(self, posSize, size=None):
        View.__init__(self, posSize)
        self._size = size or (posSize[2], posSize[3])
        self._nsView = FlippedView.alloc().initWithFrame_(((0, 0), self._size))

    def __setattr__(self, name, value):
        object.__setattr__(self, name, value)
        if isinstance(value, View) and not name.startswith("_"):
            value._place(self._size)
            self._nsView.addSubview_(value.getNSView())


class Box(View):
    """A flat rounded shape: no border, solid fill, exactly the frame it is given."""

    def __init__(self, posSize, fill, radius):
        View.__init__(self, posSize)
        b = AppKit.NSBox.alloc().initWithFrame_(((0, 0), (10, 10)))
        b.setBoxType_(K("NSBoxCustom", None, 4))
        b.setBorderWidth_(0)
        b.setCornerRadius_(radius)
        b.setFillColor_(fill)
        b.setTitlePosition_(K("NSNoTitle", None, 0))
        b.setContentViewMargins_((0, 0))
        self._nsView = b

    def getNSBox(self):
        return self._nsView


class Button(View):
    """A button with no bezel; the plugin draws its shape with a Box and sets its words or icon."""

    def __init__(self, posSize, title="", callback=None):
        View.__init__(self, posSize)
        b = AppKit.NSButton.alloc().initWithFrame_(((0, 0), (10, 10)))
        b.setTitle_(title)
        b.setBezelStyle_(K("NSBezelStyleRegularSquare", "NSRegularSquareBezelStyle", 2))
        self._target = _target_for(self, callback)
        b.setTarget_(self._target)
        b.setAction_("fire:")
        self._nsView = b

    def getNSButton(self):
        return self._nsView


def drawArrow(cx, cy, direction, color):
    # his reference arrow: a short thin shaft, an open 45 degree head, a sharp tip (flipped view: y grows down)
    vx, vy = {"up": (0.0, -1.0), "down": (0.0, 1.0), "left": (-1.0, 0.0), "right": (1.0, 0.0)}[direction]
    L, head = 4.5, 5.0
    tip = (cx + vx * L, cy + vy * L); tail = (cx - vx * L, cy - vy * L); px, py = -vy, vx
    p = AppKit.NSBezierPath.bezierPath()
    p.moveToPoint_(tail); p.lineToPoint_(tip)
    p.moveToPoint_((tip[0] - vx * head + px * head, tip[1] - vy * head + py * head)); p.lineToPoint_(tip)
    p.lineToPoint_((tip[0] - vx * head - px * head, tip[1] - vy * head - py * head))
    p.setLineWidth_(1.1)
    p.setLineCapStyle_(K("NSLineCapStyleButt", "NSButtLineCapStyle", 0))
    p.setLineJoinStyle_(K("NSLineJoinStyleMiter", "NSMiterLineJoinStyle", 0))
    color.set(); p.stroke()


def _quad():
    class AARawQuad(AppKit.NSView):
        # a rounded square cut in four by its diagonals: each quarter is the arrow for its side
        def isFlipped(self):
            return True

        def acceptsFirstMouse_(self, event):
            return True

        def innerRect(self):
            # the inner circle (the numbers), centred, so the diagonals cut it in four like the pad
            b = self.bounds(); w, h = b.size.width, b.size.height; D = self.innerDiameter
            return (((w - D) / 2, (h - D) / 2), (D, D))

        def resetCursorRects(self):
            # the pointing hand over the arrow ring only (around the circle's square); the circle is for typing
            b = self.bounds(); w, h = b.size.width, b.size.height
            (ix, iy), (iw, ih) = self.innerRect()
            hand = AppKit.NSCursor.pointingHandCursor()
            self.addCursorRect_cursor_(((ix, iy), (iw, ih)), AppKit.NSCursor.IBeamCursor())   # the circle: typing
            for r in (((0, 0), (w, iy)), ((0, iy + ih), (w, h - iy - ih)), ((0, iy), (ix, ih)), ((ix + iw, iy), (w - ix - iw, ih))):
                self.addCursorRect_cursor_(r, hand)

        def quarter_(self, event):
            # which quarter (by the diagonals), and whether the click is inside the numbers' circle
            pt = self.convertPoint_fromView_(event.locationInWindow(), None)
            w, h = self.bounds().size.width, self.bounds().size.height
            inside = (pt.x - w / 2) ** 2 + (pt.y - h / 2) ** 2 <= (self.innerDiameter / 2) ** 2
            dx, dy = (pt.x - w / 2) / w, (pt.y - h / 2) / h          # scaled, so the split follows the diagonals
            if abs(dx) > abs(dy):
                return ("right" if dx > 0 else "left"), inside
            return ("down" if dy > 0 else "up"), inside

        def side_(self, event):
            side, inside = self.quarter_(event)
            return None if inside else side

        def mouseDown_(self, event):
            side, inside = self.quarter_(event)
            if inside:                                               # a quarter of the circle: type in its number
                self.pressed = None
                if getattr(self, "focusCallback", None): self.focusCallback(side)
                return
            self.pressed = side; self.setNeedsDisplay_(True)

        def mouseUp_(self, event):
            side = getattr(self, "pressed", None)
            self.pressed = None; self.setNeedsDisplay_(True)
            if side and side == self.side_(event) and getattr(self, "callback", None):
                self.callback(side)

        def drawRect_(self, rect):
            b = self.bounds(); w, h = b.size.width, b.size.height; c = (w / 2, h / 2)
            shape = AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(b, self.radius, self.radius)
            self.fill.set(); shape.fill()
            AppKit.NSGraphicsContext.saveGraphicsState(); shape.addClip()
            corners = {"up": ((0, 0), (w, 0)), "right": ((w, 0), (w, h)), "down": ((w, h), (0, h)), "left": ((0, h), (0, 0))}
            side = getattr(self, "pressed", None)
            if side:
                t = AppKit.NSBezierPath.bezierPath(); a, z = corners[side]
                t.moveToPoint_(c); t.lineToPoint_(a); t.lineToPoint_(z); t.closePath()
                self.pressFill.set(); t.fill()
            inner = AppKit.NSBezierPath.bezierPathWithOvalInRect_(self.innerRect())
            # lighter: half way from the pad colour to the inner colour, mixed at draw time so light and dark both follow
            mix = self.fill.colorUsingColorSpace_(AppKit.NSColorSpace.sRGBColorSpace())
            other = self.innerFill.colorUsingColorSpace_(AppKit.NSColorSpace.sRGBColorSpace())
            c = mix.blendedColorWithFraction_ofColor_(self.innerMix, other) if mix is not None and other is not None else None
            (c or self.innerFill).set(); inner.fill()
            lines = AppKit.NSBezierPath.bezierPath()
            lines.moveToPoint_((0, 0)); lines.lineToPoint_((w, h)); lines.moveToPoint_((w, 0)); lines.lineToPoint_((0, h))
            lines.setLineWidth_(1); self.line.set(); lines.stroke()
            AppKit.NSGraphicsContext.restoreGraphicsState()
            e = self.arrowInset
            for d, (x, y) in (("up", (w / 2, e)), ("down", (w / 2, h - e)), ("left", (e, h / 2)), ("right", (w - e, h / 2))):
                drawArrow(x, y, d, self.ink)
    return AARawQuad


QuadClass = _cls("AARawQuad", _quad)


class Quad(View):
    """The four-way square: click a quarter to run callback("up" / "down" / "left" / "right")."""

    def __init__(self, posSize, callback, fill, pressFill, line, ink, radius=10, arrowInset=14,
                 innerFill=None, innerDiameter=80, focusCallback=None):
        View.__init__(self, posSize)
        v = QuadClass.alloc().initWithFrame_(((0, 0), (posSize[2], posSize[3])))
        v.callback = callback; v.fill = fill; v.pressFill = pressFill; v.line = line; v.ink = ink
        v.radius = radius; v.arrowInset = arrowInset; v.pressed = None
        v.innerFill = innerFill or fill; v.innerDiameter = innerDiameter; v.innerMix = 0.5; v.focusCallback = focusCallback
        v.setAutoresizingMask_(K("NSViewWidthSizable", None, 2))          # stretches with the palette
        v.setNeedsDisplay_(True)
        self._nsView = v


def _link():
    class AARawLink(AppKit.NSButton):
        # a borderless button that shows the pointing hand, for a link
        def resetCursorRects(self):
            self.addCursorRect_cursor_(self.bounds(), AppKit.NSCursor.pointingHandCursor())
    return AARawLink


LinkClass = _cls("AARawLink", _link)


class LinkButton(View):
    """An invisible button over something (the logo) that opens a web address."""

    def __init__(self, posSize, url):
        View.__init__(self, posSize)
        b = LinkClass.alloc().initWithFrame_(((0, 0), (10, 10)))
        b.setTitle_(""); b.setBordered_(False); b.setTransparent_(True)
        self._url = url
        self._target = _target_for(self, lambda sender: AppKit.NSWorkspace.sharedWorkspace().openURL_(
            AppKit.NSURL.URLWithString_(self._url)))
        b.setTarget_(self._target); b.setAction_("fire:")
        self._nsView = b

    def getNSButton(self):
        return self._nsView


class HelpButton(View):
    """The system round "?" button."""

    def __init__(self, posSize, callback=None):
        View.__init__(self, posSize)
        b = AppKit.NSButton.alloc().initWithFrame_(((0, 0), (21, 21)))
        b.setTitle_("")
        b.setBezelStyle_(K("NSBezelStyleHelpButton", "NSHelpButtonBezelStyle", 9))
        self._target = _target_for(self, callback)
        b.setTarget_(self._target)
        b.setAction_("fire:")
        self._nsView = b

    def getNSButton(self):
        return self._nsView


class Segmented(View):
    """A small system segmented control (one choice): it takes the system look and accent colour."""

    def __init__(self, posSize, titles, callback=None):
        View.__init__(self, posSize)
        c = AppKit.NSSegmentedControl.alloc().initWithFrame_(((0, 0), (posSize[2], posSize[3])))
        c.setSegmentCount_(len(titles))
        c.setControlSize_(K("NSControlSizeSmall", "NSSmallControlSize", 1))
        c.setFont_(AppKit.NSFont.systemFontOfSize_(AppKit.NSFont.smallSystemFontSize()))
        c.cell().setTrackingMode_(K("NSSegmentSwitchTrackingSelectOne", None, 0))
        each = (posSize[2] - 4.0) / len(titles)
        for i, title in enumerate(titles):
            c.setLabel_forSegment_(title, i)
            c.setWidth_forSegment_(each, i)
        self._target = _target_for(self, callback)
        c.setTarget_(self._target)
        c.setAction_("fire:")
        self._nsView = c

    def getNSSegmentedControl(self):
        return self._nsView

    def get(self):
        return int(self._nsView.selectedSegment())

    def set(self, i):
        self._nsView.setSelectedSegment_(int(i))


class TextBox(View):
    """A line of words that is not edited."""

    def __init__(self, posSize, text="", sizeStyle="regular", alignment="left"):
        View.__init__(self, posSize)
        t = AppKit.NSTextField.labelWithString_(text) if hasattr(AppKit.NSTextField, "labelWithString_") else AppKit.NSTextField.alloc().init()
        if not hasattr(AppKit.NSTextField, "labelWithString_"):
            t.setStringValue_(text); t.setBezeled_(False); t.setDrawsBackground_(False); t.setEditable_(False); t.setSelectable_(False)
        t.setFont_(AppKit.NSFont.systemFontOfSize_(11 if sizeStyle == "small" else 13))
        t.setAlignment_({"left": K("NSTextAlignmentLeft", "NSLeftTextAlignment", 0), "right": K("NSTextAlignmentRight", "NSRightTextAlignment", 2),
                         "center": CENTER}[alignment])
        t.setLineBreakMode_(K("NSLineBreakByTruncatingTail", None, 4))
        self._nsView = t

    def getNSTextField(self):
        return self._nsView

    def set(self, text):
        self._nsView.setStringValue_(text)

    def get(self):
        return self._nsView.stringValue()


class EditText(TextBox):
    """A field the designer types in; the callback runs on every change, like vanilla's."""

    def __init__(self, posSize, text="", callback=None):
        View.__init__(self, posSize)
        t = AppKit.NSTextField.alloc().initWithFrame_(((0, 0), (10, 10)))
        t.setStringValue_(text)
        t.setFont_(AppKit.NSFont.systemFontOfSize_(13))
        self._target = _target_for(self, callback)
        t.setDelegate_(self._target)
        self._nsView = t


class ImageView(View):
    def __init__(self, posSize):
        View.__init__(self, posSize)
        v = AppKit.NSImageView.alloc().initWithFrame_(((0, 0), (10, 10)))
        v.setImageScaling_(K("NSImageScaleProportionallyDown", None, 0))
        self._nsView = v

    def getNSImageView(self):
        return self._nsView

    def setImage(self, imageObject=None):
        self._nsView.setImage_(imageObject)


class Popover(object):
    """A popover; controls assigned as attributes go inside it."""

    def __init__(self, size):
        object.__setattr__(self, "_content", Group((0, 0) + tuple(size)))
        controller = AppKit.NSViewController.alloc().init()
        controller.setView_(self._content.getNSView())
        p = AppKit.NSPopover.alloc().init()
        p.setContentSize_(size)
        p.setBehavior_(K("NSPopoverBehaviorTransient", None, 1))
        p.setContentViewController_(controller)
        object.__setattr__(self, "_controller", controller)
        object.__setattr__(self, "_popover", p)

    def __setattr__(self, name, value):
        setattr(self._content, name, value)

    def __getattr__(self, name):
        return getattr(self._content, name)

    def open(self, parentView, preferredEdge="left"):
        view = parentView.getNSView() if isinstance(parentView, View) else parentView
        edge = {"left": K("NSMinXEdge", None, 0), "right": K("NSMaxXEdge", None, 2),
                "top": K("NSMinYEdge", None, 1), "bottom": K("NSMaxYEdge", None, 3)}[preferredEdge]
        self._popover.showRelativeToRect_ofView_preferredEdge_(view.bounds(), view, edge)

    def close(self):
        self._popover.close()
