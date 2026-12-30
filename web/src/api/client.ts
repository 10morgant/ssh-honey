export function redirectToLogin() {
    const next = location.pathname + location.search + location.hash
    location.assign(`/login?next=${encodeURIComponent(next)}`)
}

export const post = <T>(url: string, body: unknown) =>
    api<T>(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)})

export async function api<T>(url: string, init?: RequestInit): Promise<T> {
    const response = await fetch(url, init)
    if (response.status === 401) {
        redirectToLogin()
        throw new Error('Logged out')
    }
    if (!response.ok) throw new Error((await response.text()) || response.statusText)
    return response.json() as Promise<T>
}
