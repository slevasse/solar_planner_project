"""Terms, method, sources and licence."""

import streamlit as st

from .. import library, places
from ..words import texts
from .state import t

# After GitHub Pages is switched on, this can be the address of the site.
DOCUMENTATION = "https://github.com/slevasse/solar_planner_project/blob/main/docs/use/index.md"


def show() -> None:
    st.header(t("page_help"))
    st.subheader(t("how_title"))
    st.write(t("how_text"))
    st.write(t("disclaimer") + " " + t("not_validated"))
    st.subheader(t("docs_title"))
    st.write(t("docs_text"))
    st.link_button(t("docs_open"), DOCUMENTATION)
    st.subheader(t("glossary"))
    for key in texts("en"):
        if key.startswith("term_"):
            st.markdown(f"**{t(key)}**  \n{t('about_' + key.removeprefix('term_'))}")
    st.subheader(t("credits"))
    for credit in (
            "PVGIS © European Commission, Joint Research Centre",
            "Open-Meteo.com (CC BY 4.0), with SARAH-3 data from EUMETSAT CM SAF",
            t("source_copernicus"), t("source_household"), t("source_pattern"), places.CREDIT, library.CREDIT,
            "timezone-boundary-builder, OpenStreetMap contributors (ODbL)",
            t("source_market"), "Leaflet (BSD-2-Clause)"):
        st.write(f"- {credit}")
    st.caption(t("licence"))
