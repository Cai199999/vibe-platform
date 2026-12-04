import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import { FullstackClarificationDialog } from '../ArchitectPanel.jsx'

describe('FullstackClarificationDialog', () => {
  it('CODE 失败展示“同一 Run 内继续修复”，不误导用户改契约', () => {
    const html = renderToStaticMarkup(
      <FullstackClarificationDialog
        failureKind="CODE"
        problems={[]}
        technicalErrors={[
          { code: 'CODER_ERROR', message: 'bcrypt 安装失败', agent: 'BackendCoder' },
        ]}
        purposeQuestions={[
          { questionId: 'q_goal', prompt: '这个功能最终要帮用户完成什么？' },
        ]}
        fallbackError="BackendCoder 失败"
        note=""
        onNoteChange={() => {}}
        submitting={false}
        onSubmit={() => {}}
        onClose={() => {}}
      />,
    )

    expect(html).toContain('data-failure-kind="CODE"')
    expect(html).toContain('生成失败，需要补充信息')
    expect(html).toContain('在同一 Run 内继续修复')
    expect(html).toContain('提交并继续修复')
    expect(html).toContain('CODER_ERROR')
    expect(html).not.toContain('契约需要重新澄清')
    expect(html).not.toContain('回到契约并重新澄清')
  })

  it('CONTRACT 失败保留回到 Architect 修订契约的语义', () => {
    const html = renderToStaticMarkup(
      <FullstackClarificationDialog
        failureKind="CONTRACT"
        problems={[{ code: 'undeclared_interaction_route', message: '未声明路由' }]}
        note=""
        onNoteChange={() => {}}
        submitting={false}
        onSubmit={() => {}}
        onClose={() => {}}
      />,
    )

    expect(html).toContain('data-failure-kind="CONTRACT"')
    expect(html).toContain('契约需要重新澄清')
    expect(html).toContain('未声明路由')
    expect(html).toContain('回到契约并重新澄清')
    expect(html).not.toContain('生成失败，需要补充信息')
  })
})
