"""
学术文献自动抓取 - Streamlit Web 应用
使用 Crossref API + ISSN 精准过滤抓取最新学术论文
"""

import streamlit as st
import requests
from datetime import datetime, timedelta
from typing import List, Dict, Optional
import time

# 页面配置
st.set_page_config(
    page_title="学术文献自动抓取系统",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Crossref API 配置
CROSSREF_API_WORKS = "https://api.crossref.org/works"
CROSSREF_API_JOURNALS = "https://api.crossref.org/journals"

# 第一重保障：本地硬编码词典 - 存放高频期刊，避免网络请求和通用词混淆
KNOWN_JOURNALS = {
    "applied linguistics": "0142-6001",
    "system": "0346-251x",
    "tesol quarterly": "0039-8322",
    "elt journal": "0951-0893",
    "language learning": "0023-8333",
    "modern language journal": "0026-7902",
    "relc journal": "0033-6882",
    "language teaching research": "1362-1688",
    "second language research": "0267-6583",
    "studies in second language acquisition": "0272-2631"
}


def get_journal_issn(journal_name: str) -> Optional[str]:
    """
    三重保障机制获取期刊 ISSN
    第一重：检查本地硬编码词典
    第二重：不适用（在主函数中处理直接输入 ISSN 的情况）
    第三重：严苛的在线名称比对
    """
    # 第一重：检查本地词典
    normalized_name = journal_name.lower().strip()
    if normalized_name in KNOWN_JOURNALS:
        issn = KNOWN_JOURNALS[normalized_name]
        return issn, journal_name  # 返回用户输入的原始名称

    # 第三重：严苛的在线名称比对
    try:
        params = {
            'query': journal_name,
            'rows': 20  # 获取更多结果以提高匹配率
        }

        response = requests.get(CROSSREF_API_JOURNALS, params=params, timeout=30)
        response.raise_for_status()
        data = response.json()

        if 'message' in data and 'items' in data['message']:
            items = data['message']['items']

            # 严格遍历所有结果，寻找完全匹配的期刊名称
            for journal in items:
                if 'title' in journal:
                    api_title = journal['title'].lower().strip()

                    # 100% 完全匹配才接受
                    if api_title == normalized_name:
                        if 'ISSN' in journal and len(journal['ISSN']) > 0:
                            issn = journal['ISSN'][0]
                            actual_title = journal['title']
                            return issn, actual_title

        # 如果没有找到完全匹配的结果
        return None, None

    except Exception as e:
        st.error(f"获取 ISSN 时出错：{str(e)}")
        return None, None


def format_authors(authors: List[Dict]) -> str:
    """格式化作者列表"""
    if not authors:
        return "作者未知"

    author_names = []
    for author in authors[:5]:
        given = author.get('given', '')
        family = author.get('family', '')
        if given and family:
            author_names.append(f"{given} {family}")
        elif family:
            author_names.append(family)

    if len(authors) > 5:
        author_names.append("et al.")

    return ", ".join(author_names) if author_names else "作者未知"


def fetch_papers_by_issn(issn: str, journal_name: str, cutoff_date: datetime, progress_container) -> List[Dict]:
    """
    第二步：通过 ISSN 精准获取文献（带分页）
    使用 filter=issn:{ISSN},from-pub-date:{date} 精准过滤
    移除了硬性上限和本地过滤逻辑
    """
    all_papers = []
    offset = 0
    rows_per_page = 100
    cutoff_date_str = cutoff_date.strftime("%Y-%m-%d")
    page_num = 1

    try:
        while True:
            # 构建查询参数 - 使用 ISSN 精准过滤
            params = {
                'filter': f'issn:{issn},from-pub-date:{cutoff_date_str}',
                'rows': rows_per_page,
                'offset': offset,
                'select': 'title,author,published-print,published-online,DOI,container-title,abstract',
                'mailto': 'polite@example.com'
            }

            # 显示当前抓取进度
            progress_container.info(f"📖 正在抓取 **{journal_name}** (ISSN: {issn}) 第 {page_num} 页...")

            # 发送请求
            response = requests.get(CROSSREF_API_WORKS, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            if 'message' not in data or 'items' not in data['message']:
                break

            items = data['message']['items']

            # 如果没有更多数据，退出循环
            if not items:
                break

            # 处理当前页的数据
            # 因为使用了 ISSN 精准过滤，所有返回的文章都是该期刊的，无需再做本地过滤
            for item in items:
                # 提取发表日期
                pub_date = None
                if 'published-print' in item and 'date-parts' in item['published-print']:
                    date_parts = item['published-print']['date-parts'][0]
                    pub_date = datetime(
                        date_parts[0],
                        date_parts[1] if len(date_parts) > 1 else 1,
                        date_parts[2] if len(date_parts) > 2 else 1
                    )
                elif 'published-online' in item and 'date-parts' in item['published-online']:
                    date_parts = item['published-online']['date-parts'][0]
                    pub_date = datetime(
                        date_parts[0],
                        date_parts[1] if len(date_parts) > 1 else 1,
                        date_parts[2] if len(date_parts) > 2 else 1
                    )

                paper = {
                    'journal': item.get('container-title', [journal_name])[0] if isinstance(item.get('container-title'), list) else journal_name,
                    'title': item.get('title', ['无标题'])[0] if isinstance(item.get('title'), list) else '无标题',
                    'authors': format_authors(item.get('author', [])),
                    'date': pub_date.strftime('%Y-%m-%d') if pub_date else '日期未知',
                    'doi': item.get('DOI', ''),
                    'abstract': item.get('abstract', '').replace('<jats:p>', '').replace('</jats:p>', '').replace('<jats:title>Abstract</jats:title>', '').strip() if 'abstract' in item else ''
                }
                all_papers.append(paper)

            progress_container.success(f"✓ 第 {page_num} 页完成，获取 {len(items)} 篇论文")

            # 如果返回的数据少于每页数量，说明已经是最后一页
            if len(items) < rows_per_page:
                break

            # 准备抓取下一页
            offset += rows_per_page
            page_num += 1

            # 礼貌性延迟
            time.sleep(1)

        progress_container.success(f"🎉 **{journal_name}** 抓取完成！共获取 **{len(all_papers)}** 篇论文")

    except requests.exceptions.RequestException as e:
        progress_container.error(f"❌ 网络请求失败：{str(e)}")
    except Exception as e:
        progress_container.error(f"❌ 处理错误：{str(e)}")

    return all_papers


def generate_markdown_content(all_papers: Dict[str, List[Dict]], days: int) -> str:
    """生成 Markdown 内容"""
    total_count = sum(len(papers) for papers in all_papers.values())
    cutoff_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

    md_content = f"# 学术文献检索结果\n\n"
    md_content += f"**检索日期**: {datetime.now().strftime('%Y年%m月%d日')}\n\n"
    md_content += f"**时间范围**: {cutoff_date} 至今（最近 {days} 天）\n\n"
    md_content += f"**论文总数**: {total_count} 篇\n\n"
    md_content += "---\n\n"

    for journal, papers in all_papers.items():
        if papers:
            md_content += f"## {journal}\n\n"
            md_content += f"*共 {len(papers)} 篇*\n\n"

            for i, paper in enumerate(papers, 1):
                md_content += f"### {i}. {paper['title']}\n\n"
                md_content += f"**作者**: {paper['authors']}\n\n"
                md_content += f"**发表日期**: {paper['date']}\n\n"
                md_content += f"**DOI**: [{paper['doi']}](https://doi.org/{paper['doi']})\n\n"

                if paper['abstract']:
                    md_content += f"**摘要**: {paper['abstract']}\n\n"

                md_content += "---\n\n"

    return md_content


def main():
    """主函数"""

    # 标题
    st.title("📚 学术文献自动抓取系统")
    st.markdown("### 基于 ISSN 精准过滤技术")
    st.markdown("---")

    # 侧边栏
    with st.sidebar:
        st.header("⚙️ 检索配置")

        # 期刊输入
        journals_input = st.text_area(
            "目标期刊名称",
            value="Applied Linguistics, System",
            help="输入期刊名称（多个用逗号隔开）或直接输入 ISSN（格式：ISSN:xxxx-xxxx）",
            height=100
        )

        # 时间范围滑块
        days_range = st.slider(
            "抓取时间范围（天）",
            min_value=7,
            max_value=365,
            value=30,
            step=1,
            help="选择抓取最近多少天内发表的论文"
        )

        st.markdown("---")

        # 开始检索按钮
        search_button = st.button("🚀 开始检索", type="primary", use_container_width=True)

        st.markdown("---")
        st.caption("💡 本系统使用 ISSN 精准过滤，杜绝无关文献")

    # 主界面
    if search_button:
        # 解析期刊列表
        journals = [j.strip() for j in journals_input.split(',') if j.strip()]

        if not journals:
            st.error("❌ 请至少输入一个期刊名称！")
            return

        # 计算截止日期
        cutoff_date = datetime.now() - timedelta(days=days_range)

        st.info(f"🔍 正在检索 **{len(journals)}** 个期刊，时间范围：**{cutoff_date.strftime('%Y-%m-%d')}** 至今")

        # 第一步：获取所有期刊的 ISSN（三重保障机制）
        st.subheader("📋 第一步：获取期刊 ISSN")
        issn_container = st.container()

        journal_issn_map = {}  # 存储期刊名 -> (ISSN, 实际名称) 的映射

        with issn_container:
            for journal in journals:
                # 第二重保障：检查是否直接输入了 ISSN
                if journal.upper().startswith("ISSN:"):
                    # 提取 ISSN 部分
                    issn = journal[5:].strip()  # 去掉 "ISSN:" 前缀
                    journal_issn_map[journal] = (issn, f"期刊 (ISSN: {issn})")
                    st.success(f"✓ **{journal}** → 直接使用 ISSN: `{issn}` 🎯")
                else:
                    # 使用三重保障机制获取 ISSN
                    with st.spinner(f"正在查询 {journal} 的 ISSN..."):
                        issn, actual_title = get_journal_issn(journal)

                        if issn:
                            journal_issn_map[journal] = (issn, actual_title)
                            # 检查是否来自本地词典
                            if journal.lower().strip() in KNOWN_JOURNALS:
                                st.success(f"✓ **{journal}** → ISSN: `{issn}` 📚 (来自本地词典)")
                            else:
                                st.success(f"✓ **{journal}** → ISSN: `{issn}` (官方名称: {actual_title})")
                        else:
                            st.error(f"❌ 未找到与 **{journal}** 完全匹配的期刊。建议直接输入其 ISSN（格式为：ISSN:xxxx-xxxx）进行精准抓取。")

        if not journal_issn_map:
            st.error("❌ 未能获取任何期刊的 ISSN，无法继续检索")
            return

        st.markdown("---")

        # 第二步：通过 ISSN 抓取文献
        st.subheader("📚 第二步：精准抓取文献")
        progress_container = st.container()

        all_papers = {}

        with st.spinner("正在抓取数据，请稍候..."):
            for journal, (issn, actual_title) in journal_issn_map.items():
                papers = fetch_papers_by_issn(issn, actual_title, cutoff_date, progress_container)
                all_papers[actual_title] = papers
                time.sleep(0.5)

        # 统计总数
        total_count = sum(len(papers) for papers in all_papers.values())

        st.markdown("---")

        # 显示统计信息
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("成功检索期刊", len(journal_issn_map))
        with col2:
            st.metric("论文总数", total_count)
        with col3:
            st.metric("时间范围", f"{days_range} 天")

        st.markdown("---")

        # 如果有结果，显示下载按钮
        if total_count > 0:
            # 生成 Markdown 内容
            md_content = generate_markdown_content(all_papers, days_range)

            # 下载按钮
            st.download_button(
                label="📥 下载为 Markdown 文件",
                data=md_content,
                file_name=f"学术文献检索_{datetime.now().strftime('%Y%m%d')}.md",
                mime="text/markdown",
                use_container_width=True
            )

            st.markdown("---")

            # 显示结果
            st.header("📄 检索结果")

            for journal, papers in all_papers.items():
                if papers:
                    st.subheader(f"📖 {journal} ({len(papers)} 篇)")

                    for i, paper in enumerate(papers, 1):
                        with st.expander(f"{i}. {paper['title']}", expanded=False):
                            col_a, col_b = st.columns([1, 3])

                            with col_a:
                                st.markdown("**发表日期**")
                                st.write(paper['date'])

                                st.markdown("**DOI**")
                                st.markdown(f"[{paper['doi']}](https://doi.org/{paper['doi']})")

                            with col_b:
                                st.markdown("**作者**")
                                st.write(paper['authors'])

                                if paper['abstract']:
                                    st.markdown("**摘要**")
                                    st.write(paper['abstract'])

                    st.markdown("---")
        else:
            st.warning("⚠️ 未找到符合条件的论文。可能原因：")
            st.markdown("""
            - 这些期刊在选定时间范围内没有发表新论文
            - Crossref 数据库更新延迟
            """)

    else:
        # 显示使用说明
        st.info("👈 请在左侧边栏配置检索参数，然后点击 **🚀 开始检索** 按钮")

        st.markdown("### 📖 使用说明")
        st.markdown("""
        1. **输入期刊名称**：在左侧文本框中输入目标期刊的英文全称，多个期刊用逗号隔开
        2. **或直接输入 ISSN**：如果期刊名称查找失败，可直接输入 `ISSN:xxxx-xxxx` 格式
        3. **选择时间范围**：使用滑块选择抓取最近多少天内发表的论文
        4. **开始检索**：点击 🚀 开始检索按钮，系统会自动抓取所有符合条件的论文
        5. **查看结果**：检索完成后，可以在页面上浏览所有论文，或下载为 Markdown 文件

        #### ✨ 核心优势
        - ✅ **三重保障机制**：本地词典 + 直接 ISSN + 严格匹配，确保精准查找
        - ✅ **ISSN 精准过滤**：杜绝"System"等通用词混淆问题
        - ✅ **自动分页抓取**：确保获取该期刊在时间范围内的全量数据
        - ✅ **实时显示进度**：清晰展示 ISSN 获取和文献抓取过程
        - ✅ **完整论文信息**：标题、作者、摘要、DOI 一应俱全
        - ✅ **一键下载**：支持导出为 Markdown 格式

        #### 📝 输入示例
        **方式一：期刊名称**
        ```
        Applied Linguistics, System, TESOL Quarterly
        ```

        **方式二：直接 ISSN**
        ```
        ISSN:0346-251X, ISSN:0142-6001
        ```

        **方式三：混合输入**
        ```
        Applied Linguistics, ISSN:0346-251X, ELT Journal
        ```

        #### 🔬 技术说明
        本系统采用"三重保障"策略：
        1. **本地词典优先**：常用期刊直接匹配，速度快、零错误
        2. **支持直接 ISSN**：绕过名称查找，100% 精准
        3. **严格在线匹配**：API 查找时要求期刊名 100% 完全匹配，避免混淆

        这种方法彻底解决了"System"等通用词汇导致的错误匹配问题。
        """)


if __name__ == "__main__":
    main()
