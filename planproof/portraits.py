"""Local vector portraits and topic markers. Colors and features come only from the alias seed."""

import streamlit as st

from .identities import seed
from .reports import inr

# Background, shading, shirt, trim
_PALETTES = (
    ("#e4dcff", "#b7a1fc", "#5d38cc", "#c1aaff"),
    ("#ccf5eb", "#78dbc9", "#0d7775", "#80f1d2"),
    ("#ffe6c1", "#ffbf71", "#c34127", "#ffc995"),
    ("#d1e9ff", "#88bafb", "#214bbf", "#81baff"),
    ("#ffdae8", "#fc9bbe", "#a92452", "#ffb2ca"),
    ("#f4f5b1", "#d7dc74", "#41653b", "#e7faaa"),
    ("#ffdfce", "#ffad87", "#413467", "#ffa479"),
    ("#c1effb", "#6ed1df", "#17445f", "#88eff4"),
)
_SKIN = (
    ("#ffd6b3", "#e99876"),
    ("#e8ad80", "#b76846"),
    ("#a86749", "#78362b"),
    ("#80452e", "#602623"),
    ("#f5b198", "#d77b65"),
    ("#c6885c", "#995135"),
)
_HAIR = (
    "#282039",
    "#402435",
    "#532e23",
    "#162440",
    "#252136",
    "#903f24",
    "#573373",
    "#a35530",
)


def avatar(cid):
    v = seed(cid)
    bg, accent, shirt, trim = _PALETTES[v[3] % len(_PALETTES)]
    skin, shade = _SKIN[v[4] % len(_SKIN)]
    hair = _HAIR[v[5] % len(_HAIR)]
    style = v[6] % 7
    back = (
        '<rect x="22" y="15" width="56" height="58" rx="27"/>',
        '<path d="M16 76Q20 58 20 40C20 2 79 1 80 40Q80 59 85 76Q50 87 16 76"/>',
        '<circle cx="50" cy="22" r="16"/><rect x="23" y="16" width="54" height="47" rx="23"/>',
        '<circle cx="28" cy="28" r="16"/><circle cx="47" cy="23" r="18"/><circle cx="69" cy="29" r="17"/><rect x="19" y="26" width="62" height="39" rx="19"/>',
        '<rect x="23" y="16" width="54" height="48" rx="24"/>',
        '<circle cx="23" cy="23" r="12"/><circle cx="77" cy="23" r="12"/><rect x="21" y="14" width="58" height="58" rx="25"/>',
        '<rect x="20" y="15" width="60" height="60" rx="25"/>',
    )[style]
    front = (
        '<path d="M26 49Q14 27 31 18Q40 9 69 10L66 15Q79 14 76 44L70 35Q60 38 55 30Q41 42 30 36Z"/>',
        '<path d="M26 53Q11 13 51 14Q85 16 73 54L69 42Q54 39 47 25Q41 40 28 44Z"/>',
        '<path d="M26 52Q14 22 49 16Q79 21 74 49L69 35Q61 37 49 29Q36 39 30 36Z"/>',
        '<circle cx="29" cy="33" r="9"/><circle cx="41" cy="29" r="10"/><circle cx="53" cy="30" r="8"/><circle cx="65" cy="30" r="10"/><circle cx="73" cy="36" r="7"/>',
        f'<path d="M23 39Q20 13 51 13Q80 13 77 39Z" fill="{shirt}"/><path d="M22 37Q61 27 88 36Q94 40 86 42H23Z" fill="{trim}"/><path d="M46 25h10m-5-5v10" stroke="white" stroke-width="3"/>',
        '<path d="M25 53Q12 15 52 15Q88 17 74 54L70 39H56L52 31L50 39H30Z"/>',
        '<path d="M23 47Q12 14 51 12Q80 12 76 50Q70 33 47 31Q46 37 30 39Z"/>',
    )[style]
    accessory = ""
    if v[7] % 3 == 0:
        accessory = '<g stroke="#27213b" fill="none" stroke-width="2.1"><circle cx="39" cy="51" r="8.3"/><circle cx="61" cy="51" r="8.3"/><path d="M47 50q3-2 6 0M26 48l5 2m38 0 5-2"/></g>'
    elif v[7] % 3 == 1:
        accessory = '<g fill="#ffe386"><circle cx="24" cy="59" r="3"/><circle cx="76" cy="59" r="3"/></g>'
    if v[8] % 4 == 0:
        accessory += f'<path d="M18 48C11 6 88 3 82 48" stroke="{shirt}" stroke-width="5" fill="none"/><g fill="{trim}" stroke="{shirt}" stroke-width="3"><rect x="13" y="43" width="12" height="19" rx="5"/><rect x="75" y="43" width="12" height="19" rx="5"/></g>'
    mouth = (
        '<path d="M43 61Q50 69 57 61" stroke="#532337" stroke-linecap="round" stroke-width="2.4" fill="none"/>'
        if v[9] % 2
        else '<path d="M42 61H58C57 71 43 71 42 61" fill="#632a3c"/><path d="M44 61h12l-2 3h-8Z" fill="white"/>'
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="100" height="100">
    <defs><clipPath id="face"><circle cx="50" cy="50" r="50"/></clipPath></defs>
    <g clip-path="url(#face)">
    <rect width="100" height="100" fill="{bg}"/>
    <path d="M0 70L100 20V100H0Z" fill="{accent}"/>
    <path d="M10 34l2 5 5 2-5 2-2 5-2-5-5-2 5-2Z" fill="white"/>
    <g fill="{hair}">{back}</g>
    <path d="M9 105Q15 77 42 76H58Q86 77 91 105" fill="{shirt}"/>
    <path d="M35 78q15 26 30 0" fill="{trim}"/>
    <rect x="41" y="64" width="18" height="21" rx="8" fill="{shade}"/>
    <g fill="{skin}"><circle cx="26" cy="52" r="7"/><circle cx="74" cy="52" r="7"/><rect x="26" y="22" width="48" height="54" rx="24"/></g>
    <g fill="{hair}">{front}</g>
    <path d="M34 44q5-3 10-1m12 0q5-2 10 1" fill="none" stroke="{hair}" stroke-width="2.1" stroke-linecap="round"/>
    <g fill="#251d32"><ellipse cx="39" cy="51" rx="2.2" ry="3.2"/><ellipse cx="61" cy="51" rx="2.2" ry="3.2"/></g>
    <path d="M50 51l-2 6h4" fill="none" stroke="{shade}" stroke-linecap="round" stroke-linejoin="round" stroke-width="2"/>
    <g fill="#ee705e" opacity=".42"><ellipse cx="34" cy="58" rx="4" ry="2"/><ellipse cx="66" cy="58" rx="4" ry="2"/></g>
    {mouth}{accessory}</g></svg>"""


def topic_badge(topic):
    for group, color, icon in (
        (
            "gaming headset esports consoles streaming keyboards",
            "violet",
            "sports_esports",
        ),
        ("laptops coding gadgets audio", "blue", "devices"),
        ("beauty makeup haircare sunscreen skincare", "primary", "spa"),
        (
            "nutrition recipes cooking baking snacks coffee tea dining vegan protein",
            "orange",
            "restaurant",
        ),
        (
            "sports yoga fitness running cycling hydration wellness",
            "green",
            "fitness_center",
        ),
        (
            "tourism beaches hiking hotels travel trains camping adventure",
            "blue",
            "explore",
        ),
        ("fashion shoes jewelry shopping styling", "primary", "checkroom"),
        ("science education careers finance savings books", "green", "school"),
        ("movies music photography dance", "violet", "movie"),
    ):
        if topic in group.split():
            st.badge(topic.title(), color=color, icon=f":material/{icon}:")
            return
    st.badge(topic.title(), color="blue", icon=":material/tag:")


def portrait(person, names, heading=None):
    if person.creator not in names.names:
        return
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.image(avatar(person.creator), width=66, alt="")
        with st.container(width="content", gap="xsmall"):
            if heading:
                st.caption(heading)
            st.markdown(f"**{names.name(person.creator)}**")
            topic_badge(person.topic)


def roster(plan, names):
    if not names.names:
        return
    selected = sorted(
        (c for c in plan.pool if c.creator in plan.chosen.posts),
        key=lambda c: -plan.stats.expected[c.creator],
    )
    st.subheader("Your creator lineup", anchor=False)
    st.caption(
        "Fictional names and illustrations. Topic badges show the primary match for this brief."
    )
    with st.grid("auto", min_column_width=240, gap="small"):
        for person in selected:
            cid = person.creator
            n = plan.chosen.posts[cid]
            with st.container(border=True, gap="small"):
                portrait(person, names)
                st.markdown(f"**{plan.stats.expected[cid]:,.0f}** expected views")
                st.caption(
                    f"{n} {'post' if n == 1 else 'posts'}  /  {inr(n * person.price)}  /  {person.fit:.0%} topic fit"
                )
