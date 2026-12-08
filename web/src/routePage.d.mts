export type AppPage = 'search' | 'documents' | 'detail' | 'requests' | 'request-new' | 'request-detail' | 'admin-home' | 'admin-requests' | 'admin-request-detail' | 'admin-legacy' | 'admin-documents' | 'about' | 'demo' | 'guide' | 'activity' | 'account' | 'favorites' | 'saved' | 'work-guides' | 'work-guides-new' | 'work-guide-detail' | 'admin-work-guides' | 'notfound'
export declare function normalizedPath(path: string): string
export declare function pageForPath(path: string): AppPage
