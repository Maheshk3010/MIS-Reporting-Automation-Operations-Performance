"""Run the full project end to end: data -> pipeline -> SQL cross-check -> Excel -> charts."""

import generate_data
import build_excel_mis
import make_charts
import mis_pipeline
import sql_crosscheck

if __name__ == "__main__":
    generate_data.main()
    mis_pipeline.main()
    sql_crosscheck.main()
    build_excel_mis.main()
    make_charts.main()
    print("Done. Open output/MIS_Report_Q3_2026.xlsx")
