import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import { ClarificationForm } from '../ArchitectPanel.jsx'

describe('ClarificationForm', () => {
  it('同时展示具体错误与基于目的的问题', () => {
    const html = renderToStaticMarkup(
      <ClarificationForm
        clarification={{
          round: 1,
          maxRounds: 10,
          confidenceScore: 80,
          questions: [
            {
              questionId: 'cq_goal',
              slot: 'contract.purpose',
              type: 'free_text',
              prompt: '这个功能最终要帮用户完成什么？',
              required: true,
              options: [],
            },
          ],
          technicalErrors: [
            {
              code: 'CONTRACT_VALIDATION_FAILED',
              message: '缺少 frontend_routes',
              agent: 'Architect',
              attempt: 2,
              maxAttempts: 3,
            },
          ],
        }}
        submitting={false}
        onSubmit={() => {}}
        onCancel={() => {}}
      />,
    )

    expect(html).toContain('具体错误')
    expect(html).toContain('CONTRACT_VALIDATION_FAILED')
    expect(html).toContain('缺少 frontend_routes')
    expect(html).toContain('这个功能最终要帮用户完成什么？')
  })
})
