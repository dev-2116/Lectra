import streamlit as st
import os
from supabase import create_client, Client

def get_supabase_client() -> Client:
    try:
        url = None
        key = None
        try:
            if hasattr(st, "secrets"):
                url = st.secrets.get("supabase_url")
                key = st.secrets.get("supabase_key")
        except Exception:
            pass

        if not url:
            url = os.getenv("SUPABASE_URL")
        if not key:
            key = os.getenv("SUPABASE_KEY")
            
        if url and key and "your-project" not in url:
            return create_client(url, key)
    except Exception as e:
        print(f"Supabase client initialization notice: {e}")
    return None

supabase: Client = get_supabase_client()
