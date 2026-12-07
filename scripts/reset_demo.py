import argparse
import shutil

from config.settings import Settings


def main():
    parser = argparse.ArgumentParser(description="Delete local CivicInvoice runtime data. Stop Streamlit first.")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    if not args.confirm:
        parser.error("Pass --confirm to delete local developer data.")
    storage = Settings().storage
    if storage.is_symlink():
        parser.error("Refusing to reset a symlinked storage directory.")
    storage = storage.resolve()
    database = storage / "civic_invoice.sqlite3"
    if not database.is_file():
        parser.error("CivicInvoice database marker missing. No data deleted.")
    documents = storage / "documents"
    if documents.is_symlink():
        parser.error("Refusing to reset a symlinked document directory.")
    if documents.exists():
        shutil.rmtree(documents)
    for name in ("civic_invoice.sqlite3-shm", "civic_invoice.sqlite3-wal", "civic_invoice.sqlite3"):
        (storage / name).unlink(missing_ok=True)
    print("CivicInvoice local database and stored documents deleted.")


if __name__ == "__main__":
    main()
