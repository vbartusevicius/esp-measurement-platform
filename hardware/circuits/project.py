"""What only this project knows (see boardkit.project)."""

LIBRARY = "gateway"

PASSIVES = {
    ("R", "1R", "0603"): ("C22936", "UNI-ROYAL", "0603WAF100KT5E"),
    ("R", "220R", "0603"): ("C22962", "UNI-ROYAL", "0603WAF2200T5E"),
    ("R", "330R", "0603"): ("C23138", "UNI-ROYAL", "0603WAF3300T5E"),
    ("R", "470R", "0603"): ("C23179", "UNI-ROYAL", "0603WAF4700T5E"),
    ("R", "680R", "0603"): ("C23228", "UNI-ROYAL", "0603WAF6800T5E"),
    ("R", "750R", "0603"): ("C23241", "UNI-ROYAL", "0603WAF7500T5E"),
    ("R", "1k", "0603"): ("C21190", "UNI-ROYAL", "0603WAF1001T5E"),
    ("R", "4k7", "0603"): ("C23162", "UNI-ROYAL", "0603WAF4701T5E"),
    ("R", "5k1", "0603"): ("C23186", "UNI-ROYAL", "0603WAF5101T5E"),
    ("R", "10k", "0603"): ("C98220", "YAGEO", "RC0603FR-0710KL"),   # C25804: none at LCSC (2026-10)
    ("R", "20k", "0603"): ("C4184", "UNI-ROYAL", "0603WAF2002T5E"),
    ("R", "22k", "0603"): ("C31850", "UNI-ROYAL", "0603WAF2202T5E"),
    ("R", "51k", "0603"): ("C23196", "UNI-ROYAL", "0603WAF5102T5E"),
    ("R", "56k", "0603"): ("C23206", "UNI-ROYAL", "0603WAF5602T5E"),
    ("R", "240R", "1206"): ("C17961", "UNI-ROYAL", "1206W4F2400T5E"),
    ("R", "100k", "0603"): ("C25803", "UNI-ROYAL", "0603WAF1003T5E"),
    ("R", "120k", "0603"): ("C25808", "UNI-ROYAL", "0603WAF1203T5E"),
    ("R", "390k", "0603"): ("C23150", "UNI-ROYAL", "0603WAF3903T5E"),
    ("R", "3R3", "1206"): ("C17945", "UNI-ROYAL", "1206W4F330KT5E"),
    ("R", "27R", "2512"): ("C25478", "UNI-ROYAL", "25121WJ0270T4E"),
    ("C", "18p C0G 50V", "0603"): ("C1647", "Samsung", "CL10C180JB8NNNC"),
    ("C", "47n 50V", "0603"): ("C1622", "Samsung", "CL10B473KB8NNNC"),
    ("C", "100n 50V", "0603"): ("C149620", "YAGEO", "AC0603KRX7R9BB104"),   # C14663: none at LCSC (2026-10)
    ("C", "220n 50V", "0603"): ("C64705", "Samsung", "CL10B224KB8NNNC"),
    ("C", "1u 50V", "0603"): ("C559769", "YAGEO", "CC0603KRX7R9BB105"),   # C15849: none at LCSC (2026-11-11)
    ("C", "10u 10V", "0603"): ("C19702", "Samsung", "CL10A106KP8NNNC"),
    # 0805 for hand soldering (checked live at LCSC 2026-11-11)
    ("R", "220R", "0805"): ("C17557", "UNI-ROYAL", "0805W8F2200T5E"),
    ("R", "330R", "0805"): ("C17630", "UNI-ROYAL", "0805W8F3300T5E"),
    ("R", "470R", "0805"): ("C17710", "UNI-ROYAL", "0805W8F4700T5E"),
    ("R", "1k", "0805"): ("C17513", "UNI-ROYAL", "0805W8F1001T5E"),
    ("R", "4k7", "0805"): ("C17673", "UNI-ROYAL", "0805W8F4701T5E"),
    ("R", "10k", "0805"): ("C17414", "UNI-ROYAL", "0805W8F1002T5E"),
    ("R", "20k", "0805"): ("C4328", "UNI-ROYAL", "0805W8F2002T5E"),
    ("R", "22k", "0805"): ("C17560", "UNI-ROYAL", "0805W8F2202T5E"),
    ("R", "27k", "0805"): ("C17593", "UNI-ROYAL", "0805W8F2702T5E"),
    ("R", "56k", "0805"): ("C17756", "UNI-ROYAL", "0805W8F5602T5E"),
    ("R", "100k", "0805"): ("C149504", "UNI-ROYAL", "0805W8F1003T5E"),
    ("R", "150k", "0805"): ("C17470", "UNI-ROYAL", "0805W8F1503T5E"),
    ("R", "390k", "0805"): ("C17656", "UNI-ROYAL", "0805W8F3903T5E"),
    ("R", "470k", "0805"): ("C17709", "UNI-ROYAL", "0805W8F4703T5E"),
    ("C", "100n 50V", "0805"): ("C28233", "Samsung", "CL21B104KCFNNNE"),
    ("C", "1u 50V", "0805"): ("C28323", "Samsung", "CL21B105KBFNNNE"),
    ("C", "4u7 25V", "0805"): ("C98195", "Samsung", "CL21B475KAFNNNE"),
    ("C", "10u 25V", "0805"): ("C15850", "Samsung", "CL21A106KAYNNNE"),
    ("C", "10u 50V", "0805"): ("C440198", "Murata", "GRM21BR61H106KE43L"),
    ("C", "22u 25V", "0805"): ("C45783", "Samsung", "CL21A226MAQNNNE"),
}


def derived(variant):
    from blocks import mcu_xiao  # the blocks import this file through common

    return {"mcu_pins": mcu_xiao.MCU_PINS}


def assembly_parts(variant, spec, parts):
    hand_by_mpn = {}
    all_parts = []
    for b, board_parts in parts.items():
        for p in board_parts:
            all_parts.append((b, p))
            if p["assembly"] == "hand":
                entry = hand_by_mpn.setdefault(p["mpn"], {"p": p, "locs": []})
                entry["locs"].append(f"{b} {p['ref']}")

    items = []
    if "102010636" in hand_by_mpn:
        locs = ", ".join(hand_by_mpn["102010636"]["locs"])
        items.append({
            "item": "MCU module (hand-fitted into sockets)",
            "qty": len(hand_by_mpn["102010636"]["locs"]),
            "part": "Seeed Studio XIAO ESP32C6 Pre-Soldered (SKU 102010636)",
            "description": f"ESP32-C6 module with pre-soldered 2x7 pin headers; plugs into the two 5.0 mm female sockets ({locs})",
            "source": "Seeed Studio / Digi-Key / Mouser",
            # distributor numbers checked 2026-10-29 (Mouser listing via Findchips, Digi-Key product page)
            "mouser": "713-102010636",
            "digikey": "1597-102010636-ND",
        })
        items.append({
            "item": "XIAO sockets (hand-soldered)",
            "qty": 2 * len(hand_by_mpn["102010636"]["locs"]),
            "part": "Hong Cheng HC-PM254-5.0H-1x7PZ (LCSC C27985232): 1x7 2.54 mm female header, 5.0 mm tall",
            "description": f"1x7 female header, 2.54 mm, 5.0 mm tall, soldered into {locs}; the XIAO stays detachable",
            "source": "LCSC",
            "lcsc": "C27985232",
        })
    for mpn, label, part_desc, note in (
        ("KF350-3.5-2P", "Power screw terminal (hand-soldered THT)",
         "Cixi Kefa Elec KF350-3.5-2P (LCSC C474892): 2-pole 3.5 mm vertical THT screw terminal, 300 V / 10 A",
         "SELV 9-30 V DC input (GND / VIN+); not in the JLCPCB assembly files"),
        ("KF350-3.5-3P", "Sensor screw terminals 3P (hand-soldered THT)",
         "Cixi Kefa Elec KF350-3.5-3P (LCSC C474893): 3-pole 3.5 mm vertical THT screw terminal, 300 V / 10 A",
         "Top sensor bank poles 5-10 (IO1..IO4, GND, GND); not in the JLCPCB assembly files"),
        ("LXW128V-3.50-4P", "Sensor screw terminal 4P (hand-soldered THT)",
         "LXWCONN LXW128V-3.50-4P (LCSC C53447011): 4-pole 3.5 mm vertical THT screw terminal, 300 V / 10 A",
         "Top sensor bank poles 1-4 (+5V, +24V, 4-20mA, 0-10V); not in the JLCPCB assembly files"),
    ):
        if mpn in hand_by_mpn:
            entry = hand_by_mpn[mpn]
            locs = entry["locs"]
            items.append({
                "item": f"{label} ({', '.join(locs)})",
                "qty": len(locs),
                "part": part_desc,
                "description": note,
                "source": "LCSC",
                "lcsc": entry["p"]["lcsc"],
            })
    if any(p["mpn"] in ("QG-6428TSWCG02", "FPC-05F-14PH20") for _, p in all_parts):
        items.append({
            "item": "OLED display (14-pin 0.62 mm solder FPC)",
            "qty": 1,
            "part": "QG-6428TSWCG02 / JLX12864OLED-S096W / NFP1312-15AY (0.96 in 64x128 SSD1312 I2C)",
            "description": "0.96 in 64x128 portrait SSD1312 I2C OLED (14.0 x 28.0 x 1.22 mm); 12.0 mm x 9.3 mm flex tail folds through the 9.8 mm top notch on UI and solders directly onto the 14-pad 0.62 mm pitch footprint ui J2",
            "source": "AliExpress (1005003749452625 option OLED Bare or 1005012822182995 option White 14Pin Solder; flex marked NFP1312-34A or NFP1312-15AY) / Panelook / JLX",
        })
        items.append({
            "item": "OLED backing foam",
            "qty": 2,
            "part": "3.0 mm closed-cell PE double-sided foam tape, 2 strips 1.4 x 26 mm (stacked on the 1.0 mm VHB pre-applied on NFP1312-15AY = 4.0 mm)",
            "description": "on the UI board front under the left/right back edges of the 14.0 x 28.0 mm OLED; "
                           "compresses to 3.8 mm and presses the panel face into the cover's 1.0 mm pocket behind the window",
            "source": "any",
            "kind": "utility",   # tapes, screws, ...: in assembly_parts only, not in the electronics orders
        })

    ffc_links = [lk for lk in spec["boards"].get("interconnects", []) if lk.get("type") == "ffc"]
    if ffc_links:
        pairs = ", ".join(f"{lk['from']} {lk.get('refs', {}).get(lk['from'], 'J6')} <-> {lk['to']} {lk.get('refs', {}).get(lk['to'], 'J1')}" for lk in ffc_links)
        items.append({
            "item": "Main-to-UI FFC cable",
            "qty": len(ffc_links),
            "part": "DEALON FC-0.5A-8P-50mm (LCSC C5242661; SHOU HAN C42416274 out of stock 2026-11-09)",
            "description": f"8-pin 0.5 mm opposite-side-contact FFC, 50 mm; {pairs}",
            "source": "LCSC",
            "lcsc": "C5242661",
            "contact_side": "opposite",
        })

    if any(p["ref"] == "JP1" for _, p in all_parts):
        items.append({
            "item": "4-20 mA shunt jumper cap",
            "qty": 1,
            "part": "LCSC C100114",
            "description": "2.54 mm closed jumper cap on main JP1 (closed = 165R 4-20 mA shunt enabled; open = 0-3.3 V voltage input)",
            "source": "LCSC",
            "lcsc": "C100114",
        })

    items.append({
        "item": "Case base",
        "qty": 1,
        "part": "enclosure/base.stl",
        "description": "PETG or ASA (UL94 V-0 filament when J4 carries 230 V), 0.2 mm layers, rail channel face down; slide the populated main board in "
                       "from the open left side (terminal blocks enter the wall slots), clip THT solder tails to <= 2.5 mm, J4 and K1 to <= 1.5 mm",
        "source": "printed",
    })
    items.append({
        "item": "Case cover",
        "qty": 1,
        "part": "enclosure/cover.stl",
        "description": "PETG or ASA (UL94 V-0 filament when J4 carries 230 V), 0.2 mm layers, front face down; the two button bumps stand 0.6 mm proud, so enable "
                       "supports from the build plate (or set BUTTON_TAB boss_height = 0 for a flat face); "
                       "buttons are spring levers in the front wall with plungers (no separate parts); "
                       "its three tabs hook into the base floor and it swings shut",
        "source": "printed",
    })
    items.append({
        "item": "Case cover screws",
        "qty": 2,
        "part": "M2 x 6 mm pan-head self-tapping screw for plastic",
        "description": "through the cover's front shoulders into the base; heads end flush",
        "source": "any",
        "kind": "utility",
    })
    items.append({
        "item": "Wall box (instead of the case base, cover and their screws)",
        "qty": 1,
        "part": "box_enclosure/box_base.stl + box_enclosure/box_lid.stl",
        "description": "same material and layers as the case; print the lid face down with supports from the build plate, "
                       "because its two button bumps stand 0.6 mm proud",
        "source": "printed",
    })
    items.append({
        "item": "Wall box lid screws",
        "qty": 4,
        "part": "M3 x 10 mm pan-head screw for plastic",
        "description": "only for the wall box; corner bosses with 2.5 mm pilots",
        "source": "any",
        "kind": "utility",
    })
    items.append({
        "item": "Dial reader lid screws",
        "qty": 3,
        "part": "M2 x 6 mm pan-head self-tapping screw for plastic",
        "description": "only for the optional dial reader; lid to carrier",
        "source": "any",
        "kind": "utility",
    })
    return items
