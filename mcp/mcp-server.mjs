import { execFile } from 'node:child_process'
import { dirname, resolve } from 'node:path'
import process from 'node:process'
import readline from 'node:readline'
import { fileURLToPath } from 'node:url'

const __dirname = dirname(fileURLToPath(import.meta.url))
const CLI_PATH = resolve(__dirname, '..', 'python', 'skydive_cli.py')
const PYTHON_BIN = process.env.SKYDIVE_BRIDGE_PYTHON || 'python'

const SERVER_INFO = {
  name: 'codex_skydive',
  version: '1.0.0',
}

const TOOL_DEFINITIONS = [
  {
    name: 'skydive_status',
    description: '查询本机 Codex SkydiveBridge 守护进程与 Skydive.exe 悬浮条实时状态、UIA 可访问性、当前任务标题 (workingTitle)、草稿文本与控件坐标；可选截取顶栏截图用于视觉核验。',
    inputSchema: {
      type: 'object',
      required: [],
      additionalProperties: false,
      properties: {
        include_tree: {
          type: 'boolean',
          description: '是否返回完整的 WinUI UIA 控件树节点列表，默认 false。',
        },
        capture_screenshot: {
          type: 'boolean',
          description: '是否同时截取顶栏 Skydive 胶囊 PNG 截图并返回路径，默认 false。',
        },
      },
    },
  },
  {
    name: 'skydive_open',
    description: '唤起或展开聚焦 Codex Skydive 悬浮输入框（若进程未启动则调用官方 chatgpt-desktop.exe --open-skydive）。',
    inputSchema: {
      type: 'object',
      required: [],
      additionalProperties: false,
      properties: {},
    },
  },
  {
    name: 'skydive_send_text',
    description: '向 Codex Skydive 的 Control computer 输入框发送文本指令并提交执行（支持中文/英文/多行；支持 Enter 发送或 Ctrl+Enter 完成后自动重开，并可选等待任务结束）。',
    inputSchema: {
      type: 'object',
      required: ['text'],
      additionalProperties: false,
      properties: {
        text: {
          type: 'string',
          description: '要发送给 Skydive 执行的文本指令。',
        },
        submit: {
          type: 'boolean',
          description: '填入文本后是否立即提交（按 Enter），默认 true；传 false 仅填入草稿不提交。',
        },
        reopen_on_complete: {
          type: 'boolean',
          description: '是否使用 Ctrl+Enter 提交以在任务完成后自动重开输入框，默认 false。',
        },
        clear_existing: {
          type: 'boolean',
          description: '填入前是否清空原有草稿，默认 true。',
        },
        wait_sec: {
          type: 'number',
          description: '可选：提交后等待 Skydive 任务退出运行态的最长秒数（0 表示不等待立即返回）。',
        },
      },
    },
  },
  {
    name: 'skydive_voice_control',
    description: '控制 Codex Skydive 原生麦克风语音输入按钮（开启语音监听、停止语音监听、切换开关或展开语音面板）。适合开启后由用户对着物理麦克风直接说话。',
    inputSchema: {
      type: 'object',
      required: ['action'],
      additionalProperties: false,
      properties: {
        action: {
          type: 'string',
          enum: ['start', 'stop', 'toggle', 'expand'],
          description: '语音控制动作：start（幂等开启）、stop（幂等关闭）、toggle（切换）、expand（展开语音输入）。',
        },
      },
    },
  },
  {
    name: 'skydive_speak_command',
    description: '通过语音通道向 Codex Skydive 下发指令：使用 edge-tts 合成语音（或播放指定音频文件），自动开启 Skydive 麦克风并经由虚拟环回麦克风（VB-Cable）或显式指定扬声器（acoustic）输入语音。默认 audio_mode=auto 仅在检测到静默虚拟音频线时播放，绝不未经允许外放出声。',
    inputSchema: {
      type: 'object',
      required: [],
      additionalProperties: false,
      properties: {
        text: {
          type: 'string',
          description: '要通过 edge-tts 合成语音并喂给 Skydive 的指令文本（与 audio_file 二选一）。',
        },
        audio_file: {
          type: 'string',
          description: '要直接喂给 Skydive 的本地音频文件路径（.wav/.mp3 等，与 text 二选一）。',
        },
        voice: {
          type: 'string',
          description: '可选：覆盖 TTS 发音人（默认离线 SAPI 中文 Microsoft Huihui Desktop / 英文 Microsoft Zira Desktop）。',
        },
        tts_engine: {
          type: 'string',
          enum: ['auto', 'sapi', 'edge_tts'],
          description: '可选：TTS 引擎，默认 auto（使用零网络依赖的 Windows SAPI 离线合成；传 edge_tts 时若在线失败会自动回退 SAPI）。',
        },
        rate: {
          type: 'string',
          description: '可选：语速调节，如 "+0%"、"+10%"、"-10%"。',
        },
        audio_mode: {
          type: 'string',
          enum: ['auto', 'virtual_cable', 'acoustic'],
          description: '音频路由模式：auto（默认，有虚拟环回线则静默直喂，无则拒绝外放并提示）、virtual_cable（强制虚拟线）、acoustic（显式允许通过扬声器播报给物理麦克风）。',
        },
        output_device: {
          type: 'string',
          description: '可选：显式指定 sounddevice 输出设备序号或名称子串。',
        },
        stop_mic_after: {
          type: 'boolean',
          description: '播报完毕后是否自动点击关闭 Skydive 麦克风，默认 false。',
        },
        wait_sec: {
          type: 'number',
          description: '可选：播报后等待 Skydive 执行完成的最长秒数，默认 0。',
        },
      },
    },
  },
  {
    name: 'skydive_stop',
    description: '立即停止当前正在运行的 Codex Skydive 任务（点击 Stop Skydive 或发送官方双击 Esc），可选同时隐藏输入条。',
    inputSchema: {
      type: 'object',
      required: [],
      additionalProperties: false,
      properties: {
        hide: {
          type: 'boolean',
          description: '是否同时隐藏 Skydive 悬浮输入条，默认 false。',
        },
      },
    },
  },
  {
    name: 'skydive_list_audio',
    description: '列出本机 WASAPI/MME 音频输入输出设备，检测是否已安装可用的本机环回虚拟音频线（如 VB-Cable）以及 edge-tts/ffmpeg 就绪状态。',
    inputSchema: {
      type: 'object',
      required: [],
      additionalProperties: false,
      properties: {},
    },
  },
]

function writeMessage(msg) {
  process.stdout.write(`${JSON.stringify(msg)}\n`)
}

function writeResult(id, result) {
  writeMessage({ jsonrpc: '2.0', id, result })
}

function writeError(id, code, message) {
  writeMessage({ jsonrpc: '2.0', id: id ?? null, error: { code, message } })
}

function runCli(cliArgs, timeoutMs = 150000) {
  return new Promise((resolvePromise) => {
    execFile(
      PYTHON_BIN,
      [CLI_PATH, ...cliArgs],
      {
        encoding: 'utf8',
        timeout: timeoutMs,
        maxBuffer: 8 * 1024 * 1024,
        windowsHide: true,
      },
      (err, stdout, stderr) => {
        const text = (stdout || '').trim()
        if (text) {
          try {
            const parsed = JSON.parse(text)
            resolvePromise({ parsed, raw: text, exitError: err })
            return
          }
          catch {
            // fall through
          }
        }
        resolvePromise({
          parsed: {
            ok: false,
            error: err ? err.message : 'Empty CLI output',
            stderr: (stderr || '').trim(),
            stdout: text,
          },
          raw: text,
          exitError: err,
        })
      },
    )
  })
}

function buildCliArgsForTool(name, args) {
  switch (name) {
    case 'skydive_status': {
      const a = ['status']
      if (args.include_tree) a.push('--include-tree')
      if (args.capture_screenshot) a.push('--screenshot')
      return a
    }
    case 'skydive_open':
      return ['open']
    case 'skydive_send_text': {
      if (typeof args.text !== 'string' || !args.text.length)
        throw new Error('Parameter "text" must be a non-empty string.')
      const a = ['send-text', '--text', args.text]
      if (args.submit === false) a.push('--no-submit')
      if (args.reopen_on_complete) a.push('--reopen-on-complete')
      if (args.clear_existing === false) a.push('--keep-existing')
      if (typeof args.wait_sec === 'number' && args.wait_sec > 0) a.push('--wait-sec', String(args.wait_sec))
      return a
    }
    case 'skydive_voice_control':
      return ['voice', '--action', String(args.action || 'toggle')]
    case 'skydive_speak_command': {
      const a = ['speak']
      if (typeof args.text === 'string' && args.text.length > 0) a.push('--text', args.text)
      if (typeof args.audio_file === 'string' && args.audio_file.length > 0) a.push('--audio-file', args.audio_file)
      if (typeof args.voice === 'string' && args.voice.length > 0) a.push('--voice', args.voice)
      if (typeof args.tts_engine === 'string' && args.tts_engine.length > 0) a.push('--tts-engine', args.tts_engine)
      if (typeof args.rate === 'string' && args.rate.length > 0) a.push('--rate', args.rate)
      if (typeof args.audio_mode === 'string' && args.audio_mode.length > 0) a.push('--audio-mode', args.audio_mode)
      if (typeof args.output_device === 'string' && args.output_device.length > 0) a.push('--output-device', args.output_device)
      if (args.stop_mic_after) a.push('--stop-mic-after')
      if (typeof args.wait_sec === 'number' && args.wait_sec > 0) a.push('--wait-sec', String(args.wait_sec))
      return a
    }
    case 'skydive_stop': {
      const a = ['stop']
      if (args.hide) a.push('--hide')
      return a
    }
    case 'skydive_list_audio':
      return ['list-audio']
    default:
      throw new Error(`Unknown tool: ${String(name)}`)
  }
}

async function handleRequest(req) {
  if (!req || typeof req !== 'object')
    return

  const { id, method, params } = req
  const isNotification = id === undefined || id === null

  switch (method) {
    case 'initialize': {
      const protocolVersion = typeof params?.protocolVersion === 'string' && params.protocolVersion
        ? params.protocolVersion
        : '2024-11-05'
      writeResult(id, {
        protocolVersion,
        capabilities: { tools: {} },
        serverInfo: SERVER_INFO,
      })
      return
    }
    case 'notifications/initialized':
      return
    case 'ping':
      if (!isNotification) writeResult(id, {})
      return
    case 'tools/list':
      writeResult(id, { tools: TOOL_DEFINITIONS })
      return
    case 'tools/call': {
      const name = params?.name
      const args = params?.arguments && typeof params.arguments === 'object' ? params.arguments : {}
      try {
        const cliArgs = buildCliArgsForTool(name, args)
        const { parsed } = await runCli(cliArgs)
        const isErr = name === 'skydive_status' ? false : !parsed.ok
        writeResult(id, {
          content: [{ type: 'text', text: JSON.stringify(parsed, null, 2) }],
          isError: isErr,
        })
      }
      catch (error) {
        writeResult(id, {
          content: [{ type: 'text', text: error instanceof Error ? error.message : String(error) }],
          isError: true,
        })
      }
      return
    }
    default:
      if (!isNotification) writeError(id, -32601, `Method not found: ${String(method)}`)
  }
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity })
rl.on('line', (line) => {
  const trimmed = line.trim()
  if (!trimmed) return
  try {
    const msg = JSON.parse(trimmed)
    void handleRequest(msg)
  }
  catch (error) {
    process.stderr.write(`[codex-skydive-mcp] JSON parse error: ${error instanceof Error ? error.message : String(error)}\n`)
  }
})
