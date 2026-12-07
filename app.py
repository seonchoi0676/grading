from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from grading_service import (
    DATA_DIR,
    DB_PATH,
    ensure_database,
    find_student,
    load_all_students,
)

GRADE_ORDER = ["A", "B", "C", "F"]

GRADE_MESSAGES = {
    "A": (
        "축하합니다! 이번 학기 꾸준한 노력과 열정으로 훌륭한 성취(A 등급)를 거두셨습니다. "
        "지금의 자신감과 탐구하는 자세로 앞으로의 학업과 진로에서도 멋진 결실을 맺기를 응원합니다!"
    ),
    "B": (
        "한 학기 동안 정말 수고 많으셨습니다! 성실하게 수업과 과제에 임하여 우수한 성과(B 등급)를 이루셨네요. "
        "탄탄하게 다진 기본기를 바탕으로 다음 단계에서는 한층 더 도약하시길 진심으로 응원합니다!"
    ),
    "C": (
        "한 학기 동안 끝까지 포기하지 않고 완주하시느라 고생 많으셨습니다(C 등급). "
        "이번 학기에 배운 내용과 경험이 밑거름이 되어 앞으로 더 큰 성장을 이루실 수 있을 거예요. 힘내세요!"
    ),
    "F": (
        "이번 학기에는 아쉬운 결과(F 등급)가 나왔지만, 성적 하나가 여러분의 가능성을 결정하지는 않습니다. "
        "잠시 숨을 고르고 부족했던 부분을 차근차근 보완한다면 다음 기회에 분명 좋은 결과를 만드실 수 있습니다. 끝까지 응원합니다!"
    ),
}


def init_session_state() -> None:
    """st.session_state 초기값을 설정한다."""
    if "view_mode" not in st.session_state:
        st.session_state.view_mode = "home"  # "home" | "result"
    if "sid_input" not in st.session_state:
        st.session_state.sid_input = ""
    if "name_input" not in st.session_state:
        st.session_state.name_input = ""
    if "student_record" not in st.session_state:
        st.session_state.student_record = None
    if "search_error" not in st.session_state:
        st.session_state.search_error = ""


def handle_search() -> None:
    """[성적 조회] 버튼 클릭 시 호출되는 콜백."""
    sid = st.session_state.get("sid_input", "").strip()
    name = st.session_state.get("name_input", "").strip()

    if not sid or not name:
        st.session_state.search_error = "학번과 이름을 모두 입력해 주세요."
        st.session_state.student_record = None
        st.session_state.view_mode = "home"
        return

    record = find_student(sid, name)
    if record is None:
        st.session_state.search_error = (
            f"입력하신 학번({sid})과 이름({name})에 일치하는 학생 정보를 찾을 수 없습니다. "
            "다시 확인해 주세요."
        )
        st.session_state.student_record = None
        st.session_state.view_mode = "home"
    else:
        st.session_state.search_error = ""
        st.session_state.student_record = record
        st.session_state.view_mode = "result"


def handle_reset() -> None:
    """[조회 완료] 버튼 클릭 시 입력칸과 조회 결과를 모두 초기화하고 초기 화면으로 복귀한다."""
    st.session_state.sid_input = ""
    st.session_state.name_input = ""
    st.session_state.student_record = None
    st.session_state.search_error = ""
    st.session_state.view_mode = "home"


def render_charts(df: pd.DataFrame) -> None:
    """상단 좌우에 등급별(A, B, C, F 순서) 분포 막대그래프와 총점(total) 히스토그램을 나란히 표시한다."""
    col_bar, col_hist = st.columns(2)

    with col_bar:
        st.subheader("📊 등급별 분포 (A, B, C, F)")
        grade_counts = (
            df["grade"]
            .value_counts()
            .reindex(GRADE_ORDER, fill_value=0)
            .reset_index()
        )
        grade_counts.columns = ["grade", "count"]

        bar_chart = (
            alt.Chart(grade_counts)
            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
            .encode(
                x=alt.X(
                    "grade:N",
                    sort=GRADE_ORDER,
                    title="등급 (Grade)",
                    axis=alt.Axis(labelAngle=0),
                ),
                y=alt.Y("count:Q", title="학생 수 (명)", axis=alt.Axis(tickMinStep=1)),
                color=alt.Color(
                    "grade:N",
                    sort=GRADE_ORDER,
                    scale=alt.Scale(
                        domain=GRADE_ORDER,
                        range=["#2563eb", "#10b981", "#f59e0b", "#ef4444"],
                    ),
                    legend=None,
                ),
                tooltip=[
                    alt.Tooltip("grade:N", title="등급"),
                    alt.Tooltip("count:Q", title="인원(명)"),
                ],
            )
            .properties(height=320)
        )
        st.altair_chart(bar_chart, width="stretch")

    with col_hist:
        st.subheader("📈 총점(total) 분포 히스토그램")
        if len(df) > 0:
            hist_chart = (
                alt.Chart(df)
                .mark_bar(color="#4f46e5", opacity=0.85, stroke="white", strokeWidth=1)
                .encode(
                    x=alt.X(
                        "total:Q",
                        bin=alt.Bin(maxbins=10),
                        title="총점 구간 (Total Score)",
                    ),
                    y=alt.Y(
                        "count():Q",
                        title="학생 수 (명)",
                        axis=alt.Axis(tickMinStep=1),
                    ),
                    tooltip=[
                        alt.Tooltip("total:Q", bin=alt.Bin(maxbins=10), title="총점 구간"),
                        alt.Tooltip("count():Q", title="인원(명)"),
                    ],
                )
                .properties(height=320)
            )
            st.altair_chart(hist_chart, width="stretch")
        else:
            st.info("표시할 총점 데이터가 없습니다.")


def render_home_view(df: pd.DataFrame) -> None:
    """초기 화면(대기 상태): 분포 차트 2종 + 학번/이름 입력창 및 [성적 조회] 버튼."""
    render_charts(df)

    st.divider()
    st.subheader("🔍 개인 성적 조회")
    st.caption("본인의 학번과 이름을 정확히 입력한 후 [성적 조회] 버튼을 눌러주세요.")

    col1, col2, col_btn = st.columns([2, 2, 1])
    with col1:
        st.text_input("학번", key="sid_input", placeholder="예: 20220001")
    with col2:
        st.text_input("이름", key="name_input", placeholder="예: 홍길동 (또는 학생1)")
    with col_btn:
        st.write("")
        st.write("")
        st.button(
            "성적 조회",
            type="primary",
            width="stretch",
            on_click=handle_search,
        )

    if st.session_state.search_error:
        st.warning(st.session_state.search_error)


def render_result_view() -> None:
    """성적 조회 결과 화면: 학생 상세 성적표 + 등급별 격려 메시지 + [조회 완료] 버튼."""
    rec = st.session_state.student_record
    if rec is None:
        handle_reset()
        st.rerun()
        return

    st.subheader(f"🎓 {rec['name']} ({rec['sid']}) 학생 성적 조회 결과")

    # 주요 지표 요약 카드
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("학번", str(rec["sid"]))
    m2.metric("이름", str(rec["name"]))
    m3.metric("총점 / 순위", f"{rec['total']:.1f}점", f"{int(rec['rank'])}위")
    m4.metric("최종 등급", str(rec["grade"]))

    # 상세 성적 테이블 (학번, 이름, 중간, 기말, 출석, 과제, 총점, 순위, 등급)
    summary_df = pd.DataFrame(
        [
            {
                "학번": str(rec["sid"]),
                "이름": str(rec["name"]),
                "중간 (40)": rec["mid"],
                "기말 (40)": rec["fin"],
                "출석 (10)": rec["att"],
                "과제 (10)": rec["hw"],
                "총점 (100)": rec["total"],
                "순위": f"{int(rec['rank'])}위",
                "등급": str(rec["grade"]),
            }
        ]
    )
    st.dataframe(summary_df, width="stretch", hide_index=True)

    # 등급별 따뜻한 격려 및 응원 메시지
    grade = str(rec["grade"]).upper()
    msg = GRADE_MESSAGES.get(grade, GRADE_MESSAGES["C"])
    if grade == "A":
        st.success(f"🌟 **응원 메시지 (등급 A)**\n\n{msg}")
    elif grade == "B":
        st.info(f"👏 **응원 메시지 (등급 B)**\n\n{msg}")
    elif grade == "C":
        st.warning(f"🌱 **응원 메시지 (등급 C)**\n\n{msg}")
    else:
        st.error(f"💌 **응원 메시지 (등급 F)**\n\n{msg}")

    st.divider()
    st.button(
        "조회 완료",
        type="primary",
        on_click=handle_reset,
    )


def main() -> None:
    st.set_page_config(
        page_title="STAT2030 성적 조회 시스템",
        page_icon="🎓",
        layout="wide",
    )

    init_session_state()

    st.title("🎓 STAT2030 성적 분포 및 개인 성적 조회 시스템")

    db_ready = ensure_database(DATA_DIR, DB_PATH)
    if not db_ready:
        st.warning(
            f"데이터베이스(`{DB_PATH.name}`)가 준비되지 않았으며, "
            f"`{DATA_DIR}` 폴더 내에 원본 데이터 파일(`scr.xls`, `scr.xlsx`, `scr.csv`)이 존재하지 않습니다. "
            "데이터 파일을 추가한 뒤 화면을 새로고침해 주세요."
        )
        df_empty = pd.DataFrame(
            columns=[
                "sid",
                "name",
                "dept",
                "mid",
                "fin",
                "absent",
                "att",
                "hw",
                "total",
                "rank",
                "grade",
            ]
        )
        render_home_view(df_empty)
        return

    df_students = load_all_students(DB_PATH)

    if st.session_state.view_mode == "result" and st.session_state.student_record is not None:
        render_result_view()
    else:
        render_home_view(df_students)


if __name__ == "__main__":
    main()
