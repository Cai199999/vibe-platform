import { afterEach, describe, expect, it, vi } from 'vitest'

import { submitFullstackClarification } from '../fullstackStream.js'

describe('submitFullstackClarification', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('把目的与补充提交到全栈澄清接口', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        runId: 'fsk_1',
        clarificationId: 'fclr_1',
        revisionPrompt: '修订契约：先交付最小闭环',
      }),
    })
    vi.stubGlobal('fetch', fetchMock)

    const result = await submitFullstackClarification({
      token: 't',
      runId: 'fsk_1',
      clarificationId: 'fclr_1',
      answers: [{ questionId: 'q1', text: '先交付最小闭环' }],
      comment: '状态变更必须保留',
    })

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/runs/fsk_1/fullstack/clarifications/fclr_1/answers',
      expect.objectContaining({ method: 'POST' }),
    )
    const body = JSON.parse(fetchMock.mock.calls[0][1].body)
    expect(body.comment).toBe('状态变更必须保留')
    expect(body.answers[0].questionId).toBe('q1')
    expect(result.revisionPrompt).toContain('最小闭环')
  })

  it('缺少 runId 或 clarificationId 时直接报错', async () => {
    await expect(
      submitFullstackClarification({ runId: '', clarificationId: 'c' }),
    ).rejects.toThrow('缺少 runId 或 clarificationId')
  })
})
