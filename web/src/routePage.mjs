export function normalizedPath(path) {
  return path.length > 1 ? path.replace(/\/+$/u, '') : path
}

export function pageForPath(path) {
  const current = normalizedPath(path)
  if (current === '/') return 'search'
  if (/^\/documents\/[^/]+$/u.test(current)) return 'detail'
  if (current === '/documents') return 'documents'
  if (current === '/requests/new') return 'request-new'
  if (/^\/requests\/[^/]+$/u.test(current)) return 'request-detail'
  if (current === '/requests') return 'requests'
  if (current === '/admin') return 'admin-home'
  if (current === '/admin/legacy-documents') return 'admin-legacy'
  if (current === '/admin/documents') return 'admin-documents'
  if (current === '/work-guides') return 'work-guides'
  if (current === '/work-guides/new') return 'work-guides-new'
  if (/^\/work-guides\/[^/]+$/u.test(current)) return 'work-guide-detail'
  if (current === '/admin/work-guide-templates') return 'admin-work-guides'
  if (/^\/admin\/requests\/[^/]+$/u.test(current)) return 'admin-request-detail'
  if (current === '/admin/requests') return 'admin-requests'
  if (current === '/about') return 'about'
  if (current === '/demo') return 'demo'
  if (current === '/guide') return 'guide'
  if (current === '/activity') return 'activity'
  if (current === '/account') return 'account'
  if (current === '/favorites') return 'favorites'
  if (current === '/saved') return 'saved'
  return 'notfound'
}
