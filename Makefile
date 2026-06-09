.PHONY: audit verify manifest dashboard pages-deploy help

help:
	@echo "Targets:"
	@echo "  audit      Run lightweight public-release audit"
	@echo "  verify     Verify manuscript headline claims"
	@echo "  manifest   Regenerate SHA-256 release manifest"
	@echo "  dashboard  Launch Streamlit audit dashboard locally"
	@echo "  sync       Sync dashboard CSV summary from outputs/"
	@echo "  all-checks Run audit + verify + manifest"

audit:
	python3 scripts/run_public_release_audit.py

verify:
	python3 scripts/verify_manuscript_claims.py

manifest:
	python3 scripts/generate_release_manifest.py
	python3 scripts/generate_final_verification_report.py

sync:
	python3 scripts/sync_dashboard_summary.py

dashboard:
	streamlit run streamlit_app.py

all-checks: audit verify manifest
