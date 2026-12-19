"""Names of the Lynx's Suzy ($FC00-$FCFF) and Mikey ($FD00-$FDFF) registers and MAPCTL,
for the disassembler's operand names and comments."""
from __future__ import annotations

_SUZY16 = ["TMPADR", "TILTACUM", "HOFF", "VOFF", "VIDBAS", "COLLBAS", "VIDADR", "COLLADR", "SCBNEXT", "SPRDLINE",
           "HPOSSTRT", "VPOSSTRT", "SPRHSIZ", "SPRVSIZ", "STRETCH", "TILT", "SPRDOFF", "SPRVPOS", "COLLOFF",
           "VSIZACUM", "HSIZOFF", "VSIZOFF", "SCBADR", "PROCADR"]

NAMES: dict[int, str] = {}
for _i, _n in enumerate(_SUZY16):
    NAMES[0xFC00 + 2 * _i] = _n + "L"
    NAMES[0xFC01 + 2 * _i] = _n + "H"
NAMES.update({0xFC52: "MATHD", 0xFC53: "MATHC", 0xFC54: "MATHB", 0xFC55: "MATHA", 0xFC56: "MATHP",
              0xFC57: "MATHN", 0xFC60: "MATHH", 0xFC61: "MATHG", 0xFC62: "MATHF", 0xFC63: "MATHE",
              0xFC6C: "MATHM", 0xFC6D: "MATHL", 0xFC6E: "MATHK", 0xFC6F: "MATHJ",
              0xFC80: "SPRCTL0", 0xFC81: "SPRCTL1", 0xFC82: "SPRCOLL", 0xFC83: "SPRINIT", 0xFC88: "SUZYHREV",
              0xFC89: "SUZYSREV", 0xFC90: "SUZYBUSEN", 0xFC91: "SPRGO", 0xFC92: "SPRSYS", 0xFCB0: "JOYSTICK",
              0xFCB1: "SWITCHES", 0xFCB2: "RCART0", 0xFCB3: "RCART1", 0xFCC0: "LEDS", 0xFCC2: "PPORTSTAT",
              0xFCC3: "PPORTDATA", 0xFCC4: "HOWIE",
              0xFCF0: "LYNX_LOG", 0xFCF1: "LYNX_SIGNAL"})        # the harness channel (sdk/include/lynxlog.h)
for _t in range(8):
    for _k, _r in enumerate(("BKUP", "CTLA", "CNT", "CTLB")):
        NAMES[0xFD00 + 4 * _t + _k] = f"TIM{_t}{_r}"
for _c in range(4):
    for _k, _r in enumerate(("VOL", "SHFTFB", "OUTVAL", "L8SHFT", "TBACK", "CTL", "COUNT", "MISC")):
        NAMES[0xFD20 + 8 * _c + _k] = f"AUD{_c}{_r}"
NAMES.update({0xFD40: "ATTEN_A", 0xFD41: "ATTEN_B", 0xFD42: "ATTEN_C", 0xFD43: "ATTEN_D", 0xFD44: "MPAN",
              0xFD50: "MSTEREO", 0xFD80: "INTRST", 0xFD81: "INTSET", 0xFD87: "SYSCTL1", 0xFD88: "MIKEYHREV",
              0xFD89: "MIKEYSREV", 0xFD8A: "IODIR", 0xFD8B: "IODAT", 0xFD8C: "SERCTL", 0xFD8D: "SERDAT",
              0xFD90: "SDONEACK", 0xFD91: "CPUSLEEP", 0xFD92: "DISPCTL", 0xFD93: "PBKUP", 0xFD94: "DISPADRL",
              0xFD95: "DISPADRH", 0xFD9C: "MTEST0", 0xFD9D: "MTEST1", 0xFD9E: "MTEST2", 0xFFF9: "MAPCTL",
              0xFFFA: "NMI_VEC", 0xFFFC: "RESET_VEC", 0xFFFE: "IRQ_VEC"})
for _i in range(16):
    NAMES[0xFDA0 + _i] = f"GREEN{_i:X}"
    NAMES[0xFDB0 + _i] = f"BLUERED{_i:X}"


def name(addr: int) -> str | None:
    return NAMES.get(addr)
