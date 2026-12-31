export interface EditorTab {
  path: string
  content: string
  original: string
  saving?: boolean
  warning?: string
}

export type { Attachment } from '../workbench'

export const isDirty = (tab: EditorTab) => tab.content !== tab.original
export const contains = (dir: string, path: string) => path === dir || path.startsWith(dir + '/')
export const filename = (path: string) => path.split('/').at(-1)
export const message = (error: unknown) => (error instanceof Error ? error.message : String(error))

export async function request<T>(root: string, url: string, method = 'GET', data?: object): Promise<T> {
  const response = await fetch(url, {
    method,
    headers: { 'X-HaoCode-Root': encodeURIComponent(root), 'Content-Type': 'application/json' },
    body: data && JSON.stringify(data),
  })
  const payload = await response.json().catch(() => ({ error: '本地服务响应无效' }))
  if (!response.ok || payload.error) {
    throw new Error(payload.error || payload.detail || '文件请求失败，请重试')
  }
  return payload
}
