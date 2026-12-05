import { describe, expect, it } from 'vitest'
import {
  persistWorkspaceState,
  slimWorkspaceProjects,
} from '../useWorkspace.js'

const PROJECTS = [
  {
    id: 'proj_open',
    name: '当前项目',
    files: { 'src/App.jsx': 'export default function App(){return null}' },
  },
  {
    id: 'proj_history',
    name: '历史项目',
    files: { 'src/App.jsx': 'export default function App(){return null}' },
  },
  { id: 'proj_empty', name: '空项目', files: {} },
]

function storageProbe({ failFirst = false } = {}) {
  const writes = []
  return {
    writes,
    storage: {
      setItem(key, value) {
        writes.push({ key, value })
        if (failFirst && writes.length === 1) {
          const error = new Error('QuotaExceededError')
          error.name = 'QuotaExceededError'
          throw error
        }
      },
    },
  }
}

describe('工作区持久化', () => {
  it('只保留打开中项目的源码缓存', () => {
    const slim = slimWorkspaceProjects(PROJECTS, ['proj_open'])
    expect(slim[0].files).toEqual(PROJECTS[0].files)
    expect(slim[1].files).toEqual({})
    expect(slim[2].files).toEqual({})
  })

  it('配额不足时降级为仅结构，仍保存 activeTabId', () => {
    const { writes, storage } = storageProbe({ failFirst: true })
    const ok = persistWorkspaceState(
      {
        version: 1,
        projects: PROJECTS,
        openTabs: ['proj_open'],
        activeTabId: 'proj_open',
      },
      storage,
    )
    expect(ok).toBe(true)
    expect(writes).toHaveLength(2)
    const first = JSON.parse(writes[0].value)
    expect(first.projects[0].files).toEqual(PROJECTS[0].files)
    expect(first.projects[1].files).toEqual({})
    const retried = JSON.parse(writes[1].value)
    expect(retried.activeTabId).toBe('proj_open')
    expect(retried.openTabs).toEqual(['proj_open'])
    expect(
      retried.projects.every(
        (project) =>
          !project.files || Object.keys(project.files).length === 0,
      ),
    ).toBe(true)
  })
})
