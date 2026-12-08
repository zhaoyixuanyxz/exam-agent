import type { ReactNode } from "react";
import { Link } from "react-router-dom";

/**
 * 内容与仓库 docs/用户操作指南.md 一致，用于全站可读的流程说明。
 * 若更新文案，请同步该 markdown 与本文。
 * 视觉分层对齐工作台：白玻璃卡片、slate 主色、violet 链接与轻量强调。
 */
function Em({ children }: { children: ReactNode }) {
  return <span className="font-medium text-slate-800">{children}</span>;
}

const card = "rounded-2xl border border-slate-200/80 bg-white/90 p-4 shadow-sm";
const cardHero = "rounded-2xl border border-white/60 bg-white/80 p-4 shadow-sm backdrop-blur";
const h3 = "text-sm font-semibold text-slate-800";
const h4Step = "text-xs font-medium uppercase tracking-wide text-slate-500";
const link = "text-violet-600 underline decoration-violet-200/80 underline-offset-2 hover:text-violet-800";
const tipsBox =
  "mt-2 rounded-xl border border-violet-100/90 bg-softlilac/50 py-2 pl-3 pr-2 text-slate-600 leading-relaxed";

export function UserGuidePage() {
  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4 pb-10 text-sm text-slate-600">
      <div className="mx-auto flex max-w-3xl flex-col gap-4">
        <header className={cardHero}>
          <h2 className="text-lg font-semibold tracking-tight text-slate-800">用户操作指南</h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            面向老师 / 教研 / 自己试用：不讲术语堆砌，只讲
            <span className="text-slate-800">先干什么、后干什么、常见坑</span>。
          </p>
        </header>

        <section className={card} aria-labelledby="ug-section-1">
          <h3 id="ug-section-1" className={h3}>
            1. 顶栏 Tab 一句话
          </h3>
          <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200/80">
            <table className="w-full min-w-[480px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/95">
                  <th className="px-3 py-2.5 font-medium text-slate-600">Tab</th>
                  <th className="px-3 py-2.5 font-medium text-slate-600">你可以把它理解成…</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-slate-100 bg-white">
                  <td className="px-3 py-2">
                    <Link to="/workbench" className={link}>
                      工作台
                    </Link>
                  </td>
                  <td className="px-3 py-2 text-slate-600">
                    <Em>加工车间</Em>：把试卷导进来、拆题、分析、出练习，主要干活都在这里。
                  </td>
                </tr>
                <tr className="border-b border-slate-100 bg-slate-50/50">
                  <td className="px-3 py-2">
                    <Link to="/question-bank" className={link}>
                      题库
                    </Link>
                  </td>
                  <td className="px-3 py-2 text-slate-600">
                    <Em>成品货架</Em>：在系统里<Em>搜已经落库的题目</Em>（学科仅数理化生），像逛题库，方便找题。
                  </td>
                </tr>
                <tr className="border-b border-slate-100 bg-white">
                  <td className="px-3 py-2">
                    <Link to="/resources" className={link}>
                      资料源
                    </Link>
                  </td>
                  <td className="px-3 py-2 text-slate-600">
                    <Em>外链目录</Em>：组卷站与真题栏目入口，点开跳转对方网站，不在此镜像试题。
                  </td>
                </tr>
                <tr className="border-b border-slate-100 bg-slate-50/50">
                  <td className="px-3 py-2">
                    <Link to="/governance" className={link}>
                      治理
                    </Link>
                  </td>
                  <td className="px-3 py-2 text-slate-600">
                    <Em>质检台</Em>：给题目<Em>打审核状态</Em>（例如从「待审」到「已审」），让题库能长期用。
                  </td>
                </tr>
                <tr className="bg-white">
                  <td className="px-3 py-2">
                    <Link to="/guide" className={link}>
                      操作指南
                    </Link>
                  </td>
                  <td className="px-3 py-2 text-slate-600">
                    <Em>说明书</Em>：本页内容，讲清先干什么、后干什么。
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section className={card} aria-labelledby="ug-section-layout">
          <h3 id="ug-section-layout" className={h3}>
            2. 工作台怎么看（现在的界面）
          </h3>
          <p className="mt-3 leading-relaxed">
            中间最大一块永远是<Em>聊天记录</Em>。上面几条短条默认收着，点「展开」才弹出公告栏，关了还是聊天。手机和电脑都不会把对话顶没。
          </p>
          <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200/80">
            <table className="w-full min-w-[520px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/95">
                  <th className="px-3 py-2.5 font-medium text-slate-600">位置</th>
                  <th className="px-3 py-2.5 font-medium text-slate-600">短条</th>
                  <th className="px-3 py-2.5 font-medium text-slate-600">点开能干什么</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-slate-100 bg-white">
                  <td className="px-3 py-2 text-slate-500">聊天上面</td>
                  <td className="px-3 py-2 font-medium text-slate-800">主流程与材料</td>
                  <td className="px-3 py-2 text-slate-600">
                    三样一起看：<Em>主流程</Em>、<Em>当前目标材料</Em>、<Em>练习生成偏好</Em>
                  </td>
                </tr>
                <tr className="border-b border-slate-100 bg-slate-50/50">
                  <td className="px-3 py-2 text-slate-500">聊天上面</td>
                  <td className="px-3 py-2 font-medium text-slate-800">阶段工作</td>
                  <td className="px-3 py-2 text-slate-600">
                    结构化出结果后出现，只展开<Em>结构化结果</Em>
                  </td>
                </tr>
                <tr className="border-b border-slate-100 bg-white">
                  <td className="px-3 py-2 text-slate-500">聊天上面</td>
                  <td className="px-3 py-2 font-medium text-slate-800">产物中心</td>
                  <td className="px-3 py-2 text-slate-600">已有生成文件时出现：考点说明、练习卷、答案</td>
                </tr>
                <tr className="bg-slate-50/50">
                  <td className="px-3 py-2 text-slate-500">聊天和输入框之间</td>
                  <td className="px-3 py-2 font-medium text-slate-800">按页拆分</td>
                  <td className="px-3 py-2 text-slate-600">
                    有 PDF 就出现，<Em>就地展开/收起</Em>（不是弹窗）。不是每份卷都要点，见下面
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="mt-3 leading-relaxed">
            手机：左上角 ☰ 打开会话列表。列表从顶栏和 Tab
            <Em>下面</Em>
            往下铺，不会盖住「工作台 / 题库 / …」。点中一条后列表收起，聊天完整露出来。电脑：会话列表在左边一直在。
          </p>
          <p className="mt-2 leading-relaxed">
            底部输入区可选 PDF / Word / 链接 / 粘贴正文。切换会话时，没做完的生成可在后台继续（列表里标「生成中」）。
          </p>
          <div className="mt-4 space-y-1.5">
            <h4 className={h4Step}>按页拆分：什么时候才要点</h4>
            <p className="leading-relaxed">
              一份 PDF <Em>本来就是一套卷</Em>（月考、中考真题那种），<Em>不用点</Em>
              。那条只是因为有 PDF 才出现，不等于这一步必须做。
            </p>
            <p className="leading-relaxed">要去点的时候只有两种：</p>
            <ol className="ml-4 list-decimal space-y-1.5 marker:text-slate-400">
              <li>
                <Em>你自己知道这是合订本</Em>
                ——一本 PDF 里装着好几套卷。在确认结构化<Em>之前</Em>
                展开它，点「这是合订本」，改好页码再拆。拆完在材料里选其中一套，再走拆题、确认。
              </li>
              <li>
                <Em>系统拦住你了</Em>
                ——结构化结果里写着「待分套」，确认按钮点不了（常见是题号重复）。这时要么按页切开，要么其实只有一套，点「按单套继续」。
              </li>
            </ol>
            <div className={tipsBox}>
              <span className="font-medium text-violet-800/90">大白话</span>
              ：先看是不是好几套卷订在一份文件里；不是就别理这条，是才在确认结构化前拆开。
            </div>
          </div>
        </section>

        <section className={`${card} space-y-4`} aria-labelledby="ug-section-2">
          <h3 id="ug-section-2" className={h3}>
            3. 推荐主流程（第一次用，按这个来最顺）
          </h3>

          <div className="space-y-1.5">
            <h4 className={h4Step}>第 1 步：一定从「工作台」开始</h4>
            <ol className="ml-4 list-decimal space-y-1.5 marker:text-slate-400">
              <li>
                换会话：电脑点左边列表；手机点 ☰，点一条后列表会收起。
              </li>
              <li>
                底部上传或粘贴试卷 → 看短条「主流程与材料」里的进度。
              </li>
              <li>
                「阶段工作」出现后，展开<Em>结构化结果</Em> → 核对 → <Em>确认结构化</Em>。
              </li>
              <li>
                <Em>只有确认成功，系统才认可「这道题正式进库」</Em>
                ，后面「题库」才有真数据可玩。
              </li>
              <li>
                出练习前可在「主流程与材料」里改<Em>练习生成偏好</Em>；生成文件在「产物中心」下载。
              </li>
            </ol>
            <div className={tipsBox}>
              <span className="font-medium text-violet-800/90">大白话</span>
              ：没在结构化结果里点「确认」，等于菜还没切好，后面货架没东西。聊天一直在，短条用完就关。
            </div>
          </div>

          <div className="space-y-1.5">
            <h4 className={h4Step}>第 2 步：看货 →「题库」Tab</h4>
            <ol className="ml-4 list-decimal space-y-1.5 marker:text-slate-400">
              <li>
                点顶栏 <Link to="/question-bank" className={link}>「题库」</Link>。
              </li>
              <li>用<Em>关键词</Em>搜题干，翻列表；点某一行，右边能看到摘要。</li>
              <li>这里适合：<Em>找题、看来源、和题目打交道</Em>，不必再回到聊天里翻长记录。</li>
            </ol>
            <div className={tipsBox}>
              <span className="font-medium text-violet-800/90">大白话</span>：工作台负责「生产」；题库负责「找做好的货」。
            </div>
          </div>

          <div className="space-y-1.5">
            <h4 className={h4Step}>第 3 步：把关（可选）→「治理」Tab</h4>
            <ol className="ml-4 list-decimal space-y-1.5 marker:text-slate-400">
              <li>
                点 <Link to="/governance" className={link}>「治理」</Link>，列表里出现的是<Em>待你处理的题目</Em>（和「质量/审核」设计有关，若列表空，多半是库里暂无待处理项或尚未沉淀题目）。
              </li>
              <li>选题目，改<Em>审核状态</Em>并保存。</li>
            </ol>
            <div className={tipsBox}>
              <span className="font-medium text-violet-800/90">大白话</span>：题库能「用」，治理让题库「能管」。
            </div>
          </div>

          <div className="space-y-1.5">
            <h4 className={h4Step}>第 4 步：「资料源」（可选）</h4>
            <p className="leading-relaxed">
              打开 <Link to="/resources" className={link}>「资料源」</Link>
              ，按类型、学段、学科筛选外链目录；点开跳转对方网站。本页不镜像试题。
            </p>
          </div>

        </section>

        <section className={card} aria-labelledby="ug-section-3">
          <h3 id="ug-section-3" className={h3}>
            4. 最短路径
          </h3>
          <ul className="mt-3 space-y-2.5 text-slate-600">
            <li className="rounded-xl border border-slate-200/80 bg-slate-50/80 p-3">
              <span className="font-medium text-slate-800">场景 A：我只想把这套卷子变成题、能搜到</span>
              <p className="mt-1.5 text-sm text-slate-600">
                单套卷<Em>不要点按页拆分</Em>。工作台上传 → 展开阶段工作，<Em>确认</Em>结构化 → 去
                <Link to="/question-bank" className={link}>
                  「题库」
                </Link>
                搜一搜。
              </p>
            </li>
            <li className="rounded-xl border border-slate-200/80 bg-slate-50/80 p-3">
              <span className="font-medium text-slate-800">场景 B：合订本要拆成几套再做</span>
              <p className="mt-1.5 text-sm text-slate-600">
                上传 PDF → 在聊天下方展开「按页拆分」→ 标合订本、填页码、拆分 → 再确认其中一套。单套卷不要走这一步。
              </p>
            </li>
            <li className="rounded-xl border border-slate-200/80 bg-slate-50/80 p-3">
              <span className="font-medium text-slate-800">场景 C：出练习卷</span>
              <p className="mt-1.5 text-sm text-slate-600">
                确认并分析完考点 → 在「主流程与材料」里改练习生成偏好 → 聊天里出练习 → 「产物中心」下载。
              </p>
            </li>
          </ul>
        </section>

        <section className={card} aria-labelledby="ug-section-4">
          <h3 id="ug-section-4" className={h3}>
            5. 常见问题（一看就懂）
          </h3>
          <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200/80">
            <table className="w-full min-w-[520px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/95">
                  <th className="px-3 py-2.5 font-medium text-slate-600">现象</th>
                  <th className="px-3 py-2.5 font-medium text-slate-600">常见原因</th>
                  <th className="px-3 py-2.5 font-medium text-slate-600">你可以怎么做</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-slate-100 bg-white">
                  <td className="px-3 py-2 align-top font-medium text-slate-800">题库是空的，或很冷清</td>
                  <td className="px-3 py-2 align-top text-slate-500">还没「确认」结构化，或没做过几套卷</td>
                  <td className="px-3 py-2 align-top text-slate-600">
                    回 <Link to="/workbench" className={link}>工作台</Link>，展开阶段工作把材料确认
                  </td>
                </tr>
                <tr className="border-b border-slate-100 bg-slate-50/50">
                  <td className="px-3 py-2 align-top font-medium text-slate-800">手机上看不见聊天 / 列表挡住 Tab</td>
                  <td className="px-3 py-2 align-top text-slate-500">列表从屏幕顶上盖下来，或短条全展开</td>
                  <td className="px-3 py-2 align-top text-slate-600">
                    列表应在 Tab 下方；点一条会话后会收起。短条用完就关
                  </td>
                </tr>
                <tr className="border-b border-slate-100 bg-white">
                  <td className="px-3 py-2 align-top font-medium text-slate-800">找不到练习题量设置</td>
                  <td className="px-3 py-2 align-top text-slate-500">不在「阶段工作」里</td>
                  <td className="px-3 py-2 align-top text-slate-600">展开「主流程与材料」，最下面是练习生成偏好</td>
                </tr>
                <tr className="border-b border-slate-100 bg-slate-50/50">
                  <td className="px-3 py-2 align-top font-medium text-slate-800">聊天下面多了一条「按页拆分」</td>
                  <td className="px-3 py-2 align-top text-slate-500">有 PDF 就会出现，不等于必须拆</td>
                  <td className="px-3 py-2 align-top text-slate-600">
                    <Em>一套卷不用点</Em>。只有合订本，或确认不了写着「待分套」时才展开
                  </td>
                </tr>
                <tr className="border-b border-slate-100 bg-white">
                  <td className="px-3 py-2 align-top font-medium text-slate-800">结构化确认点不了</td>
                  <td className="px-3 py-2 align-top text-slate-500">材料处于「待分套」</td>
                  <td className="px-3 py-2 align-top text-slate-600">合订本就按页拆开；其实只有一套就点「按单套继续」</td>
                </tr>
                <tr className="border-b border-slate-100 bg-slate-50/50">
                  <td className="px-3 py-2 align-top font-medium text-slate-800">治理里没有题</td>
                  <td className="px-3 py-2 align-top text-slate-500">当前没有待你处理的那类状态</td>
                  <td className="px-3 py-2 align-top text-slate-600">有题进库、且流程设计会往治理送时才会有</td>
                </tr>
                <tr className="bg-white">
                  <td className="px-3 py-2 align-top font-medium text-slate-800">资料源打不开</td>
                  <td className="px-3 py-2 align-top text-slate-500">对方网站限制或需登录</td>
                  <td className="px-3 py-2 align-top text-slate-600">
                    那是对方网站；这里只给入口，不镜像。
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <p className="px-1 text-center text-xs text-slate-500">
          文档版本：与工作台「聊天为主、短条弹窗」布局配套；面向老师备课，以实际界面为准。
        </p>
      </div>
    </div>
  );
}