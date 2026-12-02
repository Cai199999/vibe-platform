import { afterEach, describe, expect, it, vi } from 'vitest'

import { submitFlywheelFeedback } from '../flywheelClient.js'

describe('flywheelClient', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('提交反馈时携带结果与说明', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ created: true, feedback: { id: 'fb_1' } }),
    })
    vi.stubGlobal('fetch', fetchMock)

    const result = await submitFlywheelFeedback({
      token: 't',
      projectId: 'p1',
      runId: 'run_1',
      outcome: 'rejected',
      comment: '列表没有刷新',
    })

    expect(result).toMatchObject({ created: true })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/flywheel/feedback')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body)).toMatchObject({
      projectId: 'p1',
      runId: 'run_1',
      outcome: 'rejected',
      comment: '列表没有刷新',
      category: 'quality',
    })
    expect(init.headers.Authorization).toBe('Bearer t')
  })

  it('失败时抛出服务端消息', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 400,
        json: async () => ({ message: '至少提供 outcome 或 rating 之一' }),
      }),
    )
    await expect(
      submitFlywheelFeedback({ runId: 'run_1', outcome: '' }),
    ).rejects.toThrow('至少提供 outcome 或 rating 之一')
  })
})
