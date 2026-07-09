
from __future__ import annotations

from pathlib import Path
from typing import Iterable

import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st


st.set_page_config(
    page_title="Northwind Analytics - Sales, Segmentation & Risk",
    page_icon="📊",
    layout="wide",
)


# =========================
# Helpers
# =========================

def duong_dan_du_lieu_mac_dinh() -> str:
    candidates = [
        Path.cwd() / "northwind_analytics.duckdb",
        Path.cwd() / "data" / "northwind_analytics.duckdb",
        Path.cwd() / "output" / "northwind_analytics.duckdb",
        Path("D:/NorthWind/Northwind_Analytics/northwind_analytics.duckdb"),
        Path("D:/NorthWind/Northwind_Gon/northwind_analytics.duckdb"),
    ]
    for path in candidates:
        if path.exists():
            return str(path)
    return str(candidates[0])


@st.cache_data(show_spinner=False)
def truy_van(db_path: str, sql: str, params: tuple = ()) -> pd.DataFrame:
    db_file = Path(db_path)
    if not db_file.exists():
        raise FileNotFoundError(f"Không tìm thấy file DuckDB: {db_file}")

    con = duckdb.connect(str(db_file), read_only=True)
    try:
        return con.execute(sql, list(params)).df()
    finally:
        con.close()


def bang_ton_tai(db_path: str, schema_name: str, table_name: str) -> bool:
    result = truy_van(
        db_path,
        """
        SELECT COUNT(*) AS total
        FROM information_schema.tables
        WHERE table_schema = ? AND table_name = ?
        """,
        (schema_name, table_name),
    )
    return int(result.iloc[0]["total"]) > 0


def dinh_dang_tien(value) -> str:
    if pd.isna(value):
        return "$0.00"
    return f"${float(value):,.2f}"


def dinh_dang_so(value) -> str:
    if pd.isna(value):
        return "0"
    return f"{float(value):,.0f}"


def dinh_dang_phan_tram(value) -> str:
    if pd.isna(value):
        return "N/A"
    return f"{float(value):.2%}"


def tao_dieu_kien_loc(
    years: Iterable[int],
    countries: Iterable[str],
    year_expr: str,
    country_expr: str,
) -> tuple[str, tuple]:
    conditions: list[str] = []
    params: list[object] = []

    years = list(years)
    countries = list(countries)

    if years:
        conditions.append(f"{year_expr} IN (" + ", ".join(["?"] * len(years)) + ")")
        params.extend(years)

    if countries:
        conditions.append(f"{country_expr} IN (" + ", ".join(["?"] * len(countries)) + ")")
        params.extend(countries)

    return (" AND ".join(conditions) if conditions else "1=1", tuple(params))


def hien_thi_file_missing(error: Exception) -> None:
    st.error("Không mở được file DuckDB hoặc thiếu bảng cần thiết.")
    st.code(str(error))
    st.markdown(
        """
        Kiểm tra nhanh:
        1. Đã chạy notebook `Northwind_Analytics.ipynb` đến cell cuối chưa?
        2. File `northwind_analytics.duckdb` có nằm đúng thư mục đang chạy Streamlit không?
        3. Notebook đã đóng kết nối DuckDB ở cell cuối chưa?
        4. Đường dẫn ở sidebar có đúng không?
        """
    )
    st.stop()


# =========================
# Header
# =========================

st.title("📊 Northwind Analytics")
st.caption(
    "Báo cáo bán hàng • KMeans segmentation • 90-day inactivity risk • Priority customer list"
)

with st.sidebar:
    st.header("1. Chọn dữ liệu")
    db_path = st.text_input(
        "Đường dẫn file `northwind_analytics.duckdb`",
        value=duong_dan_du_lieu_mac_dinh(),
    )

    if st.button("🔄 Làm mới dashboard", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.info(
        "Dashboard này bám theo notebook mới: không còn Apriori/bán kèm; trọng tâm là KPI, "
        "phân khúc khách hàng và risk score 90 ngày."
    )


try:
    years = truy_van(
        db_path,
        """
        SELECT DISTINCT EXTRACT(year FROM order_date)::INTEGER AS order_year
        FROM mart.vw_order_sales
        ORDER BY order_year
        """,
    )["order_year"].dropna().astype(int).tolist()

    countries = truy_van(
        db_path,
        """
        SELECT DISTINCT country
        FROM mart.vw_order_sales
        WHERE country IS NOT NULL
        ORDER BY country
        """,
    )["country"].dropna().tolist()

except Exception as error:
    hien_thi_file_missing(error)


with st.sidebar:
    st.header("2. Bộ lọc KPI bán hàng")
    selected_years = st.multiselect("Năm", years, default=years)
    selected_countries = st.multiselect("Quốc gia khách hàng", countries, default=countries)

if not selected_years or not selected_countries:
    st.warning("Vui lòng chọn ít nhất một năm và một quốc gia.")
    st.stop()


where_order, params_order = tao_dieu_kien_loc(
    selected_years,
    selected_countries,
    "EXTRACT(year FROM s.order_date)::INTEGER",
    "s.country",
)
where_line, params_line = tao_dieu_kien_loc(
    selected_years,
    selected_countries,
    "s.order_year",
    "s.country",
)


tab_kpi, tab_segment, tab_risk, tab_priority, tab_quality = st.tabs(
    [
        "📈 KPI Sales & Customer",
        "👥 KMeans Segmentation",
        "🤖 90-Day Inactivity Risk",
        "🎯 Priority Customers",
        "✅ Data Quality & DWH",
    ]
)


# =========================
# Tab 1: KPI
# =========================

with tab_kpi:
    st.subheader("KPI Sales & Customer")

    st.markdown(
        """
        Các KPI giá trị đơn hàng được tính từ `mart.vw_order_sales` ở grain **một đơn hàng**,
        tránh lỗi lấy trung bình trên từng dòng sản phẩm.
        """
    )

    try:
        kpi = truy_van(
            db_path,
            f"""
            WITH filtered AS (
                SELECT *
                FROM mart.vw_order_sales s
                WHERE {where_order}
            ),
            customer_orders AS (
                SELECT customer_id, COUNT(DISTINCT order_id) AS order_count
                FROM filtered
                GROUP BY customer_id
            ),
            last_complete_month AS (
                SELECT date_trunc('month', MAX(order_date)) - INTERVAL 1 DAY AS month_end
                FROM filtered
            ),
            monthly_sales AS (
                SELECT
                    date_trunc('month', order_date) AS month_start,
                    SUM(net_sales) AS net_sales
                FROM filtered
                WHERE order_date <= (SELECT month_end FROM last_complete_month)
                GROUP BY 1
            ),
            monthly_with_growth AS (
                SELECT
                    month_start,
                    net_sales,
                    LAG(net_sales) OVER (ORDER BY month_start) AS previous_month_sales
                FROM monthly_sales
            )
            SELECT
                COUNT(DISTINCT order_id) AS total_orders,
                COUNT(DISTINCT customer_id) AS customers_ever_purchased,
                SUM(net_sales) AS net_sales,
                SUM(net_sales) / NULLIF(COUNT(DISTINCT order_id), 0) AS average_order_value,
                (
                    SELECT AVG(CASE WHEN order_count >= 2 THEN 1.0 ELSE 0.0 END)
                    FROM customer_orders
                ) AS lifetime_repeat_customer_rate,
                (
                    SELECT (net_sales - previous_month_sales) / NULLIF(previous_month_sales, 0)
                    FROM monthly_with_growth
                    WHERE previous_month_sales IS NOT NULL
                    ORDER BY month_start DESC
                    LIMIT 1
                ) AS latest_complete_mom_growth
            FROM filtered
            """,
            params_order,
        ).iloc[0]
    except Exception as error:
        hien_thi_file_missing(error)

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Net Sales", dinh_dang_tien(kpi["net_sales"]))
    c2.metric("Total Orders", f"{int(kpi['total_orders'] or 0):,}")
    c3.metric("Customers Ever Purchased", f"{int(kpi['customers_ever_purchased'] or 0):,}")
    c4.metric("AOV", dinh_dang_tien(kpi["average_order_value"]))
    c5.metric("Lifetime Repeat Rate", dinh_dang_phan_tram(kpi["lifetime_repeat_customer_rate"]))
    c6.metric("Latest Complete MoM", dinh_dang_phan_tram(kpi["latest_complete_mom_growth"]))

    with st.expander("Cách đọc KPI"):
        st.markdown(
            """
            - **Customers Ever Purchased**: số khách từng mua trong phạm vi lọc, không đồng nghĩa với active customers hiện tại.
            - **Lifetime Repeat Rate**: tỷ lệ khách có từ 2 đơn trở lên trong toàn bộ phạm vi lọc.
            - **Latest Complete MoM**: tăng trưởng tháng hoàn chỉnh gần nhất; tháng cuối chưa đủ dữ liệu được loại bỏ.
            - **Số lượng bán** ở bảng category là tổng `quantity` ở cấp dòng đơn hàng, không phải số đơn hàng.
            """
        )

    monthly = truy_van(
        db_path,
        f"""
        WITH filtered AS (
            SELECT *
            FROM mart.vw_order_sales s
            WHERE {where_order}
        ),
        last_complete_month AS (
            SELECT date_trunc('month', MAX(order_date)) - INTERVAL 1 DAY AS month_end
            FROM filtered
        )
        SELECT
            date_trunc('month', order_date) AS month_start,
            SUM(net_sales) AS net_sales,
            COUNT(DISTINCT order_id) AS total_orders,
            COUNT(DISTINCT customer_id) AS active_customers,
            AVG(net_sales) AS average_order_value
        FROM filtered
        WHERE order_date <= (SELECT month_end FROM last_complete_month)
        GROUP BY 1
        ORDER BY 1
        """,
        params_order,
    )

    country_sales = truy_van(
        db_path,
        f"""
        SELECT
            s.country,
            SUM(s.net_sales) AS net_sales,
            COUNT(DISTINCT s.order_id) AS total_orders,
            COUNT(DISTINCT s.customer_id) AS customers
        FROM mart.vw_order_sales s
        WHERE {where_order}
        GROUP BY 1
        ORDER BY net_sales DESC
        LIMIT 10
        """,
        params_order,
    )

    category_sales = truy_van(
        db_path,
        f"""
        SELECT
            s.category_name,
            SUM(s.net_sales_amount) AS net_sales,
            COUNT(DISTINCT s.order_id) AS total_orders,
            SUM(s.quantity) AS total_quantity
        FROM mart.vw_sales_analysis s
        WHERE {where_line}
        GROUP BY 1
        ORDER BY net_sales DESC
        """,
        params_line,
    )

    if not country_sales.empty and not category_sales.empty:
        total_sales = float(kpi["net_sales"] or 0)
        top_country = country_sales.iloc[0]
        top_category = category_sales.iloc[0]
        st.info(
            f"**{top_country['country']}** đang dẫn đầu theo doanh thu thuần "
            f"({float(top_country['net_sales']) / total_sales:.1%} trong phạm vi lọc). "
            f"Nhóm sản phẩm dẫn đầu là **{top_category['category_name']}** "
            f"({float(top_category['net_sales']) / total_sales:.1%})."
        )

    st.plotly_chart(
        px.line(
            monthly,
            x="month_start",
            y="net_sales",
            markers=True,
            title="Doanh thu thuần theo tháng hoàn chỉnh",
            labels={"month_start": "Tháng", "net_sales": "Doanh thu thuần"},
        ),
        use_container_width=True,
    )

    st.plotly_chart(
        px.line(
            monthly,
            x="month_start",
            y="active_customers",
            markers=True,
            title="Số khách hàng có giao dịch theo tháng hoàn chỉnh",
            labels={"month_start": "Tháng", "active_customers": "Số khách hàng có giao dịch"},
        ),
        use_container_width=True,
    )

    col1, col2 = st.columns(2)
    with col1:
        st.plotly_chart(
            px.bar(
                country_sales,
                x="country",
                y="net_sales",
                title="Top 10 quốc gia khách hàng theo doanh thu thuần",
                labels={"country": "Quốc gia khách hàng", "net_sales": "Doanh thu thuần"},
            ),
            use_container_width=True,
        )
        st.dataframe(
            country_sales.rename(
                columns={
                    "country": "Quốc gia khách hàng",
                    "net_sales": "Doanh thu thuần",
                    "total_orders": "Số đơn hàng",
                    "customers": "Khách hàng",
                }
            ).style.format({"Doanh thu thuần": "${:,.2f}"}),
            use_container_width=True,
            hide_index=True,
        )

    with col2:
        st.plotly_chart(
            px.bar(
                category_sales,
                x="category_name",
                y="net_sales",
                title="Doanh thu thuần theo nhóm sản phẩm",
                labels={"category_name": "Nhóm sản phẩm", "net_sales": "Doanh thu thuần"},
            ),
            use_container_width=True,
        )
        st.dataframe(
            category_sales.rename(
                columns={
                    "category_name": "Nhóm sản phẩm",
                    "net_sales": "Doanh thu thuần",
                    "total_orders": "Số đơn hàng",
                    "total_quantity": "Số lượng bán",
                }
            ).style.format({"Doanh thu thuần": "${:,.2f}", "Số lượng bán": "{:,.0f}"}),
            use_container_width=True,
            hide_index=True,
        )


# =========================
# Tab 2: Segmentation
# =========================

with tab_segment:
    st.subheader("Customer Segmentation bằng KMeans")

    required_tables = [
        ("analytics", "customer_current_profile"),
        ("analytics", "customer_segment_profiles"),
        ("analytics", "kmeans_summary"),
    ]
    if not all(bang_ton_tai(db_path, schema, table) for schema, table in required_tables):
        st.warning("Chưa có đủ bảng segmentation. Hãy chạy notebook đến cuối.")
    else:
        summary = truy_van(db_path, "SELECT * FROM analytics.kmeans_summary").iloc[0]
        profile = truy_van(
            db_path,
            """
            SELECT
                segment_label,
                customers,
                avg_recency_days,
                avg_orders_last_180d,
                avg_net_sales_last_180d,
                median_net_sales_last_180d
            FROM analytics.customer_segment_profiles
            ORDER BY avg_net_sales_last_180d DESC
            """,
        )
        current = truy_van(
            db_path,
            """
            SELECT
                customer_id,
                customer_name,
                country,
                recency_days,
                orders_last_180d,
                net_sales_last_180d,
                segment_label
            FROM analytics.customer_current_profile
            ORDER BY net_sales_last_180d DESC
            """,
        )

        c1, c2, c3 = st.columns(3)
        c1.metric("Số cụm được chọn", int(summary["best_k"]))
        c2.metric("Silhouette Score", f"{float(summary['best_silhouette_score']):.3f}")
        c3.metric("Số khách hàng", f"{int(summary['customer_count']):,}")

        st.caption(
            f"Feature dùng cho KMeans: {summary['features_used']}. "
            "Kết quả chỉ nên xem là phân tích khám phá hành vi."
        )

        if float(summary["best_silhouette_score"]) < 0.50:
            st.warning(
                "Silhouette Score dưới 0.50: không nên diễn giải segment như persona chắc chắn; "
                "chỉ dùng để hỗ trợ định hướng chăm sóc khách hàng."
            )

        st.plotly_chart(
            px.scatter(
                current,
                x="recency_days",
                y="net_sales_last_180d",
                size="orders_last_180d",
                color="segment_label",
                hover_name="customer_name",
                title="KMeans: Recency và doanh thu 180 ngày gần nhất",
                labels={
                    "recency_days": "Recency - ngày từ lần mua gần nhất",
                    "net_sales_last_180d": "Doanh thu thuần 180 ngày",
                    "orders_last_180d": "Số đơn 180 ngày",
                    "segment_label": "Segment",
                },
            ),
            use_container_width=True,
        )

        st.dataframe(
            profile.rename(
                columns={
                    "segment_label": "Segment",
                    "customers": "Số khách",
                    "avg_recency_days": "Recency TB",
                    "avg_orders_last_180d": "Orders 180d TB",
                    "avg_net_sales_last_180d": "Net Sales 180d TB",
                    "median_net_sales_last_180d": "Median Net Sales 180d",
                }
            ).style.format(
                {
                    "Recency TB": "{:.1f} ngày",
                    "Orders 180d TB": "{:.1f}",
                    "Net Sales 180d TB": "${:,.2f}",
                    "Median Net Sales 180d": "${:,.2f}",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )


# =========================
# Tab 3: Risk Model
# =========================

with tab_risk:
    st.subheader("90-Day Inactivity Risk")

    required_tables = [
        ("analytics", "customer_snapshot"),
        ("analytics", "model_evaluation"),
    ]
    if not all(bang_ton_tai(db_path, schema, table) for schema, table in required_tables):
        st.warning("Chưa có đủ bảng snapshot/model. Hãy chạy notebook đến cuối.")
    else:
        snapshot_summary = truy_van(
            db_path,
            """
            SELECT
                COUNT(*) AS snapshot_rows,
                COUNT(DISTINCT customer_id) AS customers,
                COUNT(DISTINCT snapshot_date) AS snapshot_dates,
                MIN(snapshot_date) AS first_snapshot_date,
                MAX(snapshot_date) AS last_snapshot_date,
                AVG(inactive_next_90d) AS overall_inactivity_rate
            FROM analytics.customer_snapshot
            """,
        ).iloc[0]

        prevalence = truy_van(
            db_path,
            """
            SELECT
                snapshot_date,
                COUNT(*) AS customers,
                SUM(inactive_next_90d) AS inactive_customers,
                AVG(inactive_next_90d) AS inactivity_rate
            FROM analytics.customer_snapshot
            GROUP BY 1
            ORDER BY 1
            """,
        )

        eval_df = truy_van(
            db_path,
            """
            SELECT
                model,
                test_rows,
                positive_rate,
                roc_auc,
                pr_auc,
                precision_at_top_20pct,
                recall_at_top_20pct,
                balanced_accuracy_at_0_5
            FROM analytics.model_evaluation
            ORDER BY pr_auc DESC
            """,
        )

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Snapshot rows", f"{int(snapshot_summary['snapshot_rows']):,}")
        c2.metric("Customers", f"{int(snapshot_summary['customers']):,}")
        c3.metric("Snapshot dates", f"{int(snapshot_summary['snapshot_dates']):,}")
        c4.metric("Overall inactivity rate", dinh_dang_phan_tram(snapshot_summary["overall_inactivity_rate"]))
        c5.metric("Last snapshot", str(pd.to_datetime(snapshot_summary["last_snapshot_date"]).date()))

        st.markdown(
            """
            **Thiết kế ML:** mỗi dòng là `customer_id × snapshot_date`. Feature chỉ nhìn 180 ngày quá khứ,
            target `inactive_next_90d` chỉ nhìn 90 ngày tương lai. Vì vậy dashboard dùng **temporal holdout**,
            không dùng random split.
            """
        )

        st.plotly_chart(
            px.line(
                prevalence,
                x="snapshot_date",
                y="inactivity_rate",
                markers=True,
                title="Tỷ lệ khách không phát sinh đơn trong 90 ngày sau snapshot",
                labels={"snapshot_date": "Snapshot date", "inactivity_rate": "Inactivity rate"},
            ),
            use_container_width=True,
        )

        st.markdown("### Đánh giá mô hình")
        st.dataframe(
            eval_df.rename(
                columns={
                    "model": "Model",
                    "test_rows": "Test rows",
                    "positive_rate": "Positive rate",
                    "roc_auc": "ROC-AUC",
                    "pr_auc": "PR-AUC",
                    "precision_at_top_20pct": "Precision@Top20%",
                    "recall_at_top_20pct": "Recall@Top20%",
                    "balanced_accuracy_at_0_5": "Balanced Accuracy@0.5",
                }
            ).style.format(
                {
                    "Positive rate": "{:.2%}",
                    "ROC-AUC": "{:.3f}",
                    "PR-AUC": "{:.3f}",
                    "Precision@Top20%": "{:.2%}",
                    "Recall@Top20%": "{:.2%}",
                    "Balanced Accuracy@0.5": "{:.3f}",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )

        best = eval_df.iloc[0]
        st.warning(
            f"Mô hình tốt nhất theo PR-AUC là **{best['model']}**, nhưng PR-AUC chỉ "
            f"**{float(best['pr_auc']):.3f}** và positive rate khoảng "
            f"**{float(best['positive_rate']):.2%}**. Vì vậy chỉ nên dùng kết quả như "
            "**risk score để xếp hạng ưu tiên**, không diễn giải là xác suất churn tuyệt đối."
        )


# =========================
# Tab 4: Priority Customers
# =========================

with tab_priority:
    st.subheader("Danh sách khách hàng cần ưu tiên")

    if not bang_ton_tai(db_path, "analytics", "customer_priority"):
        st.warning("Chưa có bảng `analytics.customer_priority`. Hãy chạy notebook đến cuối.")
    else:
        priority = truy_van(
            db_path,
            """
            SELECT
                customer_id,
                customer_name,
                country,
                score_as_of_date,
                segment_label,
                risk_model,
                risk_probability AS risk_score,
                risk_band,
                net_sales_last_180d,
                customer_value_score,
                priority_score,
                priority_level,
                suggested_action
            FROM analytics.customer_priority
            ORDER BY priority_score DESC, net_sales_last_180d DESC
            """,
        )

        priority_order = ["Very High", "High", "Medium", "Low"]
        summary = (
            priority.groupby("priority_level", as_index=False)
            .agg(
                customers=("customer_id", "count"),
                revenue_180d=("net_sales_last_180d", "sum"),
                avg_risk_score=("risk_score", "mean"),
                avg_priority_score=("priority_score", "mean"),
            )
        )
        summary["priority_level"] = pd.Categorical(
            summary["priority_level"], categories=priority_order, ordered=True
        )
        summary = summary.sort_values("priority_level")

        high_priority = priority[priority["priority_level"].isin(["Very High", "High"])]
        c1, c2, c3 = st.columns(3)
        c1.metric("Very High/High customers", f"{len(high_priority):,}")
        c2.metric("Revenue 180d cần bảo vệ", dinh_dang_tien(high_priority["net_sales_last_180d"].sum()))
        c3.metric("Top customer", str(priority.iloc[0]["customer_name"]))

        st.info(
            "Priority Score = Risk Score × Customer Value Score. "
            "Risk Score là điểm xếp hạng, không phải xác suất tuyệt đối."
        )

        st.plotly_chart(
            px.bar(
                priority.head(20).sort_values("priority_score"),
                x="priority_score",
                y="customer_name",
                orientation="h",
                color="priority_level",
                title="Top 20 khách hàng theo Priority Score = Risk × Value",
                labels={
                    "priority_score": "Priority score",
                    "customer_name": "Khách hàng",
                    "priority_level": "Priority level",
                },
            ),
            use_container_width=True,
        )

        st.markdown("### Tổng hợp theo priority level")
        st.dataframe(
            summary.rename(
                columns={
                    "priority_level": "Priority level",
                    "customers": "Số khách",
                    "revenue_180d": "Doanh thu 180 ngày",
                    "avg_risk_score": "Risk score TB",
                    "avg_priority_score": "Priority score TB",
                }
            ).style.format(
                {
                    "Doanh thu 180 ngày": "${:,.2f}",
                    "Risk score TB": "{:.3f}",
                    "Priority score TB": "{:.3f}",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )

        st.markdown("### Danh sách chi tiết")
        st.dataframe(
            priority.rename(
                columns={
                    "customer_id": "Customer ID",
                    "customer_name": "Khách hàng",
                    "country": "Quốc gia",
                    "score_as_of_date": "Score as of date",
                    "segment_label": "Segment",
                    "risk_model": "Risk model",
                    "risk_score": "Risk score",
                    "risk_band": "Risk band",
                    "net_sales_last_180d": "Net sales 180d",
                    "customer_value_score": "Customer value score",
                    "priority_score": "Priority score",
                    "priority_level": "Priority level",
                    "suggested_action": "Hành động đề xuất",
                }
            ).style.format(
                {
                    "Risk score": "{:.3f}",
                    "Net sales 180d": "${:,.2f}",
                    "Customer value score": "{:.3f}",
                    "Priority score": "{:.3f}",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )


# =========================
# Tab 5: DQ and DWH
# =========================

with tab_quality:
    st.subheader("Data Quality & Core DWH")

    st.markdown(
        """
        Luồng dữ liệu của notebook: `Northwind SQLite → stg → dwh → mart → analytics`.
        Core DWH giữ **FactOrderLine** ở grain *một sản phẩm trong một đơn hàng* và các dimension:
        `DimDate`, `DimCustomer`, `DimProduct`, `DimEmployee`, `DimShipper`.
        """
    )

    try:
        mart_summary = pd.DataFrame(
            [
                {
                    "Dataset": "mart.vw_sales_analysis",
                    "Grain": "Một sản phẩm trong một đơn hàng",
                    "Rows": int(
                        truy_van(db_path, "SELECT COUNT(*) AS n FROM mart.vw_sales_analysis").iloc[0]["n"]
                    ),
                },
                {
                    "Dataset": "mart.vw_order_sales",
                    "Grain": "Một đơn hàng",
                    "Rows": int(
                        truy_van(db_path, "SELECT COUNT(*) AS n FROM mart.vw_order_sales").iloc[0]["n"]
                    ),
                },
            ]
        )
        st.dataframe(mart_summary, use_container_width=True, hide_index=True)
    except Exception as error:
        st.warning(f"Không đọc được mart summary: {error}")

    if bang_ton_tai(db_path, "analytics", "dq_results"):
        dq = truy_van(
            db_path,
            """
            SELECT
                check_id,
                description,
                failed_rows,
                status
            FROM analytics.dq_results
            ORDER BY check_id
            """,
        )
        passed = int((dq["status"] == "PASS").sum())
        total = len(dq)

        if passed == total:
            st.success(f"{passed}/{total} kiểm tra chất lượng dữ liệu PASS.")
        else:
            st.error(f"{total - passed}/{total} kiểm tra chưa PASS. Cần xử lý trước khi tin vào KPI.")

        st.dataframe(
            dq.rename(
                columns={
                    "check_id": "Mã kiểm tra",
                    "description": "Mô tả",
                    "failed_rows": "Số dòng lỗi",
                    "status": "Kết quả",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.warning("Không thấy bảng `analytics.dq_results`.")

    if bang_ton_tai(db_path, "dwh", "customer_scd2_audit"):
        st.markdown("### SCD Type 2 audit")
        audit = truy_van(
            db_path,
            """
            SELECT
                run_timestamp,
                snapshot_date,
                load_mode,
                new_customer_count,
                changed_customer_count,
                unchanged_customer_count,
                source_customer_count
            FROM dwh.customer_scd2_audit
            ORDER BY run_timestamp DESC
            LIMIT 5
            """,
        )
        st.dataframe(
            audit.rename(
                columns={
                    "run_timestamp": "Thời điểm chạy",
                    "snapshot_date": "Snapshot date",
                    "load_mode": "Chế độ nạp",
                    "new_customer_count": "Khách mới",
                    "changed_customer_count": "Khách thay đổi",
                    "unchanged_customer_count": "Khách không đổi",
                    "source_customer_count": "Tổng khách nguồn",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )

st.divider()
st.caption("Northwind Analytics — dữ liệu mẫu phục vụ mục đích học tập. Không dùng risk score làm quyết định tự động.")
