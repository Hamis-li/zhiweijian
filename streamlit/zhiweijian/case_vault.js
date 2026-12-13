// Binary ZWJ1 portable archive. PBKDF2-SHA256, 16-byte salt, 12-byte IV, AES-GCM.
// Only the preview action sends decoded JSON to the Streamlit session.
const bytes = new TextEncoder()
const magic = bytes.encode("ZWJ1")

async function derive(password, salt) {
  const base = await crypto.subtle.importKey("raw", bytes.encode(password), "PBKDF2", false, ["deriveKey"])
  return crypto.subtle.deriveKey(
    {name: "PBKDF2", hash: "SHA-256", iterations: 600000, salt}, base,
    {name: "AES-GCM", length: 256}, false, ["encrypt", "decrypt"])
}

async function seal(text, password) {
  const salt = crypto.getRandomValues(new Uint8Array(16))
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const key = await derive(password, salt)
  const encrypted = await crypto.subtle.encrypt(
    {name: "AES-GCM", iv, additionalData: magic}, key, bytes.encode(text))
  return new Blob([magic, salt, iv, encrypted], {type: "application/octet-stream"})
}

async function unseal(blob, password, maxBytes) {
  if (!blob || blob.size <= 48 || blob.size > maxBytes + 48) throw Error("invalid")
  const buf = new Uint8Array(await blob.arrayBuffer())
  if (!magic.every((n, i) => buf[i] === n)) throw Error("invalid")
  const key = await derive(password, buf.slice(4, 20))
  const plain = await crypto.subtle.decrypt(
    {name: "AES-GCM", iv: buf.slice(20, 32), additionalData: magic}, key, buf.slice(32))
  return new TextDecoder("utf-8", {fatal: true}).decode(plain)
}

function openDatabase() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open("zhiweijian-review", 1)
    req.onupgradeneeded = () => {
      const store = req.result.createObjectStore("versions", {autoIncrement: true})
      store.createIndex("time", "time")
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = req.onblocked = () => reject(Error("storage"))
  })
}

// Wait for transaction commit before announcing success. Never evict old versions.
async function transact(mode, operation) {
  const db = await openDatabase()
  try {
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction("versions", mode)
      const request = operation(transaction.objectStore("versions"))
      transaction.oncomplete = () => resolve(request.result)
      transaction.onabort = () => reject(transaction.error)
    })
  } finally {
    db.close()
  }
}

function download(blob, id) {
  const link = document.createElement("a")
  const address = URL.createObjectURL(blob)
  link.href = address
  link.download = "知危鉴_审核版本_" + id + ".zwj"
  link.click()
  setTimeout(() => URL.revokeObjectURL(address), 30000)
}

export default function mount({parentElement, data, setTriggerValue}) {
  const el = id => parentElement.querySelector("#" + id)
  const versions = el("versions")
  const status = el("status")
  const controller = new AbortController()
  const signal = controller.signal
  const changed = () => {
    el("confirmDelete").checked = false
    el("delete").disabled = !versions.value
    el("load").disabled = !versions.value || !globalThis.crypto?.subtle
    el("copy").disabled = !versions.value
  }

  async function refresh() {
    const options = []
    await transact("readonly", store => {
      // List only timestamps and primary keys, never load the encrypted blobs here.
      const cursor = store.index("time").openKeyCursor(null, "prev")
      cursor.onsuccess = () => {
        const entry = cursor.result
        if (!entry || signal.aborted) return
        options.push(new Option("版本 " + entry.primaryKey + " · " +
          new Date(entry.key).toLocaleString("zh-CN"), entry.primaryKey))
        entry.continue()
      }
      return cursor
    })
    if (signal.aborted) return
    versions.replaceChildren(...options)
    if (!versions.length) versions.add(new Option("此浏览器尚未保存版本", ""))
    changed()
  }

  let busy = false
  function action(id, fn) {
    el(id).addEventListener("click", async () => {
      if (busy) return
      busy = true
      status.textContent = "正在处理…"
      try {
        const message = await fn()
        if (!signal.aborted) status.textContent = message
      } catch {
        if (!signal.aborted) status.textContent = "未完成操作。请检查浏览器存储权限和剩余空间，也可直接下载加密备份。"
      } finally {
        busy = false
      }
    }, {signal})
  }

  async function create(save) {
    const pw = el("password").value
    if (pw.trim().length < 10) return "请设置至少 10 个字符的独立口令。"
    if (pw !== el("repeat").value) return "两次输入的口令不一致。"
    const blob = await seal(data.content, pw)
    el("password").value = el("repeat").value = ""
    if (save) {
      const id = await transact("readwrite", store => store.add({blob, time: Date.now()}))
      await refresh()
      return "已保存版本 " + id + "。请另存一份加密文件，清除浏览器数据会移除本机版本。"
    }
    download(blob, Date.now())
    return "已请求下载。请保管好文件和口令。"
  }

  async function preview(blob) {
    const password = el("password").value
    if (!password) return "请先输入保存版本时使用的口令。"
    let content
    try {
      content = await unseal(blob, password, data.limit)
    } catch {
      el("password").value = el("repeat").value = ""
      return "无法解密。请核对口令、版本格式及文件大小。当前审核内容未改动。"
    }
    if (!signal.aborted) {
      el("password").value = el("repeat").value = ""
      setTriggerValue("preview", content)
    }
    return "已解密，请在下方核对变更。"
  }

  el("create").hidden = !data.content
  versions.addEventListener("change", changed, {signal})
  changed()
  refresh().catch(() => {
    if (!signal.aborted) status.textContent = "本机数据库暂不可用，可改用加密文件。"
    el("save").disabled = true
  })
  action("save", () => create(true))
  action("export", () => create(false))
  action("load", async () => {
    const row = await transact("readonly", store => store.get(Number(versions.value)))
    return preview(row?.blob)
  })
  action("copy", async () => {
    const id = Number(versions.value)
    const row = await transact("readonly", store => store.get(id))
    if (!row) return "此版本已移除。"
    download(row.blob, id)
    return "已请求下载加密版本 " + id + "。"
  })
  action("delete", async () => {
    if (!el("confirmDelete").checked) return "请勾选确认删除所选本机版本。"
    const id = Number(versions.value)
    await transact("readwrite", store => store.delete(id))
    await refresh()
    return "已移除本机版本 " + id + "。本次会话与已下载的文件不受影响。"
  })
  action("import", () => {
    const file = el("file").files[0]
    if (!file) return "请先选择 .zwj 加密备份。"
    return preview(file)
  })
  if (!globalThis.crypto?.subtle) {
    status.textContent = "请使用 HTTPS 或 localhost 打开，当前环境无法加密或解密。"
    for (const id of ["save", "export", "import"]) el(id).disabled = true
  }
  return () => {
    controller.abort()
    for (const id of ["password", "repeat"]) {
      const input = el(id)
      if (input) input.value = ""
    }
  }
}
