"""Use the OIDC subject and issuer as a stable, private storage namespace."""

import os
from hashlib import sha256
from pathlib import Path

import streamlit as st


def history_path(source):
    filename = "public.sqlite" if source else "studio.sqlite"
    mode = os.getenv("PLANPROOF_MODE", "local")
    if mode == "local" and st.get_option("server.address") in {
        "127.0.0.1",
        "localhost",
        "::1",
    }:
        return Path(os.getenv("PLANPROOF_DB") or Path("runs") / filename)
    if mode != "hosted":
        st.error(
            "Local mode requires a loopback address. Configure hosted sign-in first."
        )
        st.stop()
    if not st.user.is_logged_in:
        st.title("PlanProof")
        st.write("Sign in to open your private campaign history.")
        if st.button("Sign in", type="primary"):
            st.login()
        st.stop()
    email = str(st.user.get("email", "")).strip().casefold()
    subject, issuer = st.user.get("sub"), st.user.get("iss")
    allowed = {s.strip().casefold() for s in st.secrets["access"]["emails"]}
    if st.sidebar.button("Sign out"):
        st.logout()
        st.stop()
    if not (
        subject
        and issuer
        and email
        and st.user.get("email_verified") is True
        and email in allowed
    ):
        st.error("This account does not have access to this workspace.")
        st.stop()
    st.sidebar.caption(email)
    key = sha256((issuer + "\0" + subject).encode()).hexdigest()
    folder = Path(os.getenv("PLANPROOF_HISTORY", "runs/users")) / key
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder / filename
