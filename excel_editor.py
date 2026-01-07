"""
動画データExcelエディタ
- Excelファイルのアップロード・編集・保存
- OpenAIによる要約・タイトル・ラベルの自動生成
"""

import streamlit as st
import pandas as pd
import os
from io import BytesIO
from openai import OpenAI

# ページ設定
st.set_page_config(
    page_title="AIGIA | 動画データエディタ",
    page_icon="📝",
    layout="wide"
)

# カスタムCSS
st.markdown("""
<style>
    .stApp {
        background: linear-gradient(135deg, #0a0a0a 0%, #1a1a1a 100%);
    }
    h1, h2, h3 {
        color: #D4AF37 !important;
    }
    .stDataFrame {
        background-color: #2a2a2a;
    }
    .success-box {
        background-color: rgba(212, 175, 55, 0.15);
        border-left: 4px solid #D4AF37;
        padding: 10px;
        margin: 10px 0;
    }
    .warning-box {
        background-color: rgba(255, 165, 0, 0.15);
        border-left: 4px solid orange;
        padding: 10px;
        margin: 10px 0;
    }
</style>
""", unsafe_allow_html=True)

# 定数
REQUIRED_COLUMNS = ['動画番号', 'タイトル', 'ファイル名', 'メモ', 'ラベル', '文字起こし', '要点', '対象者']
SYMPTOM_KEYWORDS = ['スライス', 'フック', 'ダフリ', 'トップ', 'シャンク', '飛距離']
PHASE_KEYWORDS = ['グリップ', 'アドレス', 'バックスイング', 'ダウンスイング', 'インパクト', 'フォロー', 'テークバック']
LEVEL_KEYWORDS = ['初心者', '中級者', '上級者']


def init_openai():
    """OpenAIクライアントを初期化"""
    api_key_path = "/Users/hide/Desktop/AIGIA/フェーズ2/RAG/APIキー_20250716.txt"
    if os.path.exists(api_key_path):
        with open(api_key_path, 'r') as f:
            api_key = f.read().strip()
            return OpenAI(api_key=api_key)
    elif os.environ.get('OPENAI_API_KEY'):
        return OpenAI(api_key=os.environ.get('OPENAI_API_KEY'))
    return None


def generate_summary(client, title: str, transcript: str) -> str:
    """文字起こしから要点を生成"""
    if not transcript or len(transcript.strip()) < 10:
        return ""

    prompt = f"""以下のゴルフレッスン動画の文字起こしから、要点を100-150文字で要約してください。

タイトル: {title}

文字起こし:
{transcript[:2000]}

要約のポイント:
- この動画で学べる技術
- 具体的な練習方法
- 注意点やコツ

要約文のみを出力してください。"""

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.5,
            max_tokens=300
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        st.error(f"要約生成エラー: {e}")
        return ""


def generate_title(client, transcript: str, current_title: str = "") -> str:
    """文字起こしから検索に強いタイトルを生成"""
    if not transcript or len(transcript.strip()) < 10:
        return current_title

    prompt = f"""以下のゴルフレッスン動画の文字起こしから、検索に強いタイトルを生成してください。

現在のタイトル: {current_title}

文字起こし:
{transcript[:2000]}

タイトルの条件:
- 症状（スライス、ダフリ等）や目標（飛距離アップ等）を含める
- 具体的な技術名（インサイドアウト、ハンドファースト等）を含める
- 20-40文字程度
- 「！」を使って分かりやすく

例:
- スライス修正！インサイドアウトスイングドリル
- ダフリ解消！ハンドファースト習得法
- 飛距離アップ！下半身リードの体重移動

タイトルのみを出力してください。"""

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=100
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        st.error(f"タイトル生成エラー: {e}")
        return current_title


def generate_labels(client, title: str, transcript: str, summary: str) -> str:
    """タイトル・文字起こし・要点からラベルを生成"""
    content = f"タイトル: {title}\n要点: {summary}\n文字起こし: {transcript[:1000]}"

    prompt = f"""以下のゴルフレッスン動画の情報から、検索用ラベルをカンマ区切りで生成してください。

{content}

ラベルの種類:
- 症状: スライス, フック, ダフリ, トップ, シャンク, 飛距離不足
- フェーズ: グリップ, アドレス, バックスイング, ダウンスイング, インパクト, フォロー
- レベル: 初心者, 中級者, 上級者
- その他: 関連する技術キーワード

3-6個のラベルをカンマ区切りで出力してください。ラベルのみを出力。"""

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=100
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        st.error(f"ラベル生成エラー: {e}")
        return ""


def validate_row(row) -> list:
    """行のバリデーション"""
    warnings = []

    title = str(row.get('タイトル', ''))
    labels = str(row.get('ラベル', ''))
    summary = str(row.get('要点', ''))

    # タイトルチェック
    if not title or title == 'nan':
        warnings.append("⚠️ タイトルが空です")
    else:
        has_keyword = any(kw in title for kw in SYMPTOM_KEYWORDS + PHASE_KEYWORDS)
        if not has_keyword:
            warnings.append("💡 タイトルに症状/技術キーワードを含めると検索精度が上がります")

    # ラベルチェック
    if not labels or labels == 'nan':
        warnings.append("⚠️ ラベルが空です")

    # 要点チェック
    if not summary or summary == 'nan':
        warnings.append("⚠️ 要点が空です（文字起こしがあれば代用されます）")
    elif len(summary) < 30:
        warnings.append("💡 要点は100文字以上あると検索精度が上がります")

    return warnings


def create_empty_dataframe():
    """空のデータフレームを作成"""
    return pd.DataFrame(columns=REQUIRED_COLUMNS)


def main():
    st.title("📝 動画データエディタ")
    st.caption("Excelファイルを編集し、AIで要約・タイトル・ラベルを自動生成")

    # OpenAIクライアント初期化
    client = init_openai()
    if not client:
        st.warning("OpenAI APIキーが設定されていません。AI生成機能は使用できません。")

    # サイドバー
    with st.sidebar:
        st.header("📁 ファイル操作")

        # アップロード
        uploaded_file = st.file_uploader(
            "Excelファイルをアップロード",
            type=['xlsx', 'xls']
        )

        if uploaded_file:
            df = pd.read_excel(uploaded_file)
            st.session_state['df'] = df
            st.success(f"✅ {len(df)}件のデータを読み込みました")

        # 新規作成
        if st.button("📄 新規作成"):
            st.session_state['df'] = create_empty_dataframe()
            st.success("新規ファイルを作成しました")

        st.divider()

        # 推奨キーワード
        st.header("📌 推奨キーワード")
        st.markdown("**症状:**")
        st.code(", ".join(SYMPTOM_KEYWORDS))
        st.markdown("**フェーズ:**")
        st.code(", ".join(PHASE_KEYWORDS))
        st.markdown("**レベル:**")
        st.code(", ".join(LEVEL_KEYWORDS))

    # メインエリア
    if 'df' not in st.session_state:
        st.info("👆 サイドバーからExcelファイルをアップロードするか、新規作成してください")
        return

    df = st.session_state['df']

    # タブ
    tab1, tab2, tab3 = st.tabs(["📊 データ編集", "🤖 AI自動生成", "✅ バリデーション"])

    with tab1:
        st.subheader("データ編集")

        # 編集可能なデータエディタ
        edited_df = st.data_editor(
            df,
            num_rows="dynamic",
            use_container_width=True,
            column_config={
                "動画番号": st.column_config.NumberColumn("動画番号", width="small"),
                "タイトル": st.column_config.TextColumn("タイトル", width="large"),
                "ファイル名": st.column_config.TextColumn("ファイル名", width="medium"),
                "メモ": st.column_config.TextColumn("メモ", width="medium"),
                "ラベル": st.column_config.TextColumn("ラベル", width="medium"),
                "文字起こし": st.column_config.TextColumn("文字起こし", width="large"),
                "要点": st.column_config.TextColumn("要点", width="large"),
                "対象者": st.column_config.SelectboxColumn(
                    "対象者",
                    options=["初心者", "中級者", "上級者", "全レベル"],
                    width="small"
                ),
            },
            hide_index=True,
        )
        st.session_state['df'] = edited_df

        # ダウンロードボタン
        st.divider()
        col1, col2 = st.columns([1, 3])
        with col1:
            # Excelファイルとしてダウンロード
            output = BytesIO()
            edited_df.to_excel(output, index=False, engine='openpyxl')
            output.seek(0)

            st.download_button(
                label="💾 Excelでダウンロード",
                data=output,
                file_name="video_data.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

    with tab2:
        st.subheader("🤖 AI自動生成")

        if not client:
            st.error("OpenAI APIキーが必要です")
            return

        # 行選択
        if len(edited_df) == 0:
            st.info("データがありません。先にデータを追加してください。")
            return

        row_options = [f"{i+1}: {row.get('タイトル', '（タイトルなし）')[:30]}"
                       for i, row in edited_df.iterrows()]
        selected_row = st.selectbox("編集する行を選択", row_options)
        row_idx = int(selected_row.split(":")[0]) - 1

        current_row = edited_df.iloc[row_idx]

        st.divider()

        # 現在の値を表示
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**現在のタイトル:**")
            st.info(current_row.get('タイトル', '') or '（空）')
        with col2:
            st.markdown("**現在のラベル:**")
            st.info(current_row.get('ラベル', '') or '（空）')

        st.markdown("**現在の要点:**")
        st.info(current_row.get('要点', '') or '（空）')

        st.divider()

        # AI生成ボタン
        col1, col2, col3 = st.columns(3)

        with col1:
            if st.button("📝 タイトルを生成", use_container_width=True):
                with st.spinner("タイトルを生成中..."):
                    new_title = generate_title(
                        client,
                        str(current_row.get('文字起こし', '')),
                        str(current_row.get('タイトル', ''))
                    )
                    if new_title:
                        st.session_state['df'].at[row_idx, 'タイトル'] = new_title
                        st.success(f"✅ 生成完了: {new_title}")
                        st.rerun()

        with col2:
            if st.button("📋 要点を生成", use_container_width=True):
                with st.spinner("要点を生成中..."):
                    new_summary = generate_summary(
                        client,
                        str(current_row.get('タイトル', '')),
                        str(current_row.get('文字起こし', ''))
                    )
                    if new_summary:
                        st.session_state['df'].at[row_idx, '要点'] = new_summary
                        st.success("✅ 生成完了")
                        st.rerun()

        with col3:
            if st.button("🏷️ ラベルを生成", use_container_width=True):
                with st.spinner("ラベルを生成中..."):
                    new_labels = generate_labels(
                        client,
                        str(current_row.get('タイトル', '')),
                        str(current_row.get('文字起こし', '')),
                        str(current_row.get('要点', ''))
                    )
                    if new_labels:
                        st.session_state['df'].at[row_idx, 'ラベル'] = new_labels
                        st.success(f"✅ 生成完了: {new_labels}")
                        st.rerun()

        st.divider()

        # 一括生成
        st.subheader("🔄 一括生成")
        st.warning("⚠️ 一括生成はAPIコストがかかります。必要な行のみ選択してください。")

        col1, col2 = st.columns(2)
        with col1:
            generate_empty_only = st.checkbox("空の項目のみ生成", value=True)
        with col2:
            items_to_generate = st.multiselect(
                "生成する項目",
                ["タイトル", "要点", "ラベル"],
                default=["要点"]
            )

        if st.button("🚀 一括生成を実行", type="primary"):
            progress = st.progress(0)
            status = st.empty()

            for i, row in edited_df.iterrows():
                progress.progress((i + 1) / len(edited_df))
                status.text(f"処理中: {i+1}/{len(edited_df)}")

                transcript = str(row.get('文字起こし', ''))
                if not transcript or transcript == 'nan' or len(transcript) < 10:
                    continue

                # 要点
                if "要点" in items_to_generate:
                    current = str(row.get('要点', ''))
                    if not generate_empty_only or not current or current == 'nan':
                        new_summary = generate_summary(client, str(row.get('タイトル', '')), transcript)
                        if new_summary:
                            st.session_state['df'].at[i, '要点'] = new_summary

                # タイトル
                if "タイトル" in items_to_generate:
                    current = str(row.get('タイトル', ''))
                    if not generate_empty_only or not current or current == 'nan':
                        new_title = generate_title(client, transcript, current)
                        if new_title:
                            st.session_state['df'].at[i, 'タイトル'] = new_title

                # ラベル
                if "ラベル" in items_to_generate:
                    current = str(row.get('ラベル', ''))
                    if not generate_empty_only or not current or current == 'nan':
                        new_labels = generate_labels(
                            client,
                            str(row.get('タイトル', '')),
                            transcript,
                            str(row.get('要点', ''))
                        )
                        if new_labels:
                            st.session_state['df'].at[i, 'ラベル'] = new_labels

            status.text("✅ 完了！")
            st.success("一括生成が完了しました")
            st.rerun()

    with tab3:
        st.subheader("✅ バリデーション")

        all_valid = True

        for i, row in edited_df.iterrows():
            warnings = validate_row(row)
            if warnings:
                all_valid = False
                with st.expander(f"⚠️ 行 {i+1}: {row.get('タイトル', '（タイトルなし）')[:30]}", expanded=False):
                    for w in warnings:
                        st.markdown(w)

        if all_valid:
            st.success("✅ すべてのデータが正常です！")
        else:
            st.info("上記の警告を確認し、必要に応じて修正してください。")

        # 統計
        st.divider()
        st.subheader("📊 データ統計")

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("総件数", len(edited_df))
        with col2:
            has_title = sum(1 for _, r in edited_df.iterrows()
                          if str(r.get('タイトル', '')) not in ['', 'nan'])
            st.metric("タイトルあり", f"{has_title}/{len(edited_df)}")
        with col3:
            has_summary = sum(1 for _, r in edited_df.iterrows()
                            if str(r.get('要点', '')) not in ['', 'nan'])
            st.metric("要点あり", f"{has_summary}/{len(edited_df)}")
        with col4:
            has_labels = sum(1 for _, r in edited_df.iterrows()
                           if str(r.get('ラベル', '')) not in ['', 'nan'])
            st.metric("ラベルあり", f"{has_labels}/{len(edited_df)}")


if __name__ == "__main__":
    main()
