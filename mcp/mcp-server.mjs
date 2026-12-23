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
  version: '1.3.0',
}

const TOOL_DEFINITIONS = [
  {
    name: 'skydive_run_task',
    description: '【Agent 自主操控 Skydive 首选入口 · 零无谓额度消耗】一站式安全下发并管控一个限时文本任务：自动前置巡检（若残留 voice_listening 立即掐断、若已在运行默认拒发防重复扣费）→ 原生 UIA ValuePattern 写入并提交（绝不触碰烧额度的语音模式）→ 轮询等待完成 → 超时自动强点 Stop Skydive 防止失控空跑烧周额度。仅用于本地 CLI/文件/浏览器工具无法替代的 Windows GUI 任务，请把需求写成清晰、有明确停止条件的一句话指令。',
    inputSchema: {
      type: 'object',
      required: ['text'],
      additionalProperties: false,
      properties: {
        text: {
          type: 'string',
          description: '清晰、一步到位、带明确完成边界的文本指令（避免多轮碎聊浪费额度）。',
        },
        timeout_sec: {
          type: 'number',
          description: '硬性最长运行秒数预算（默认 60 秒）；超时后默认自动调用 Stop Skydive 止损。',
        },
        auto_stop_on_timeout: {
          type: 'boolean',
          description: '超时后是否自动停止 Skydive 防止空跑烧额度，默认 true。',
        },
        stop_if_busy: {
          type: 'boolean',
          description: '若 Skydive 当前已有任务在运行，是否先停止旧任务再下发，默认 false（默认拒发防打架/重复计费）。',
        },
        auto_continue_usage_pause: {
          type: 'boolean',
          description: '若 Skydive 弹出周额度节点暂停提示（Paused · XX% of weekly limit left + 蓝色 Continue 按钮），是否自动点击白名单 Continue 按钮继续（绝不点击 Upgrade/Buy 等付费按钮），默认 true 以防卡死自动化。',
        },
        min_weekly_limit_pct: {
          type: 'number',
          description: '自动点击 Continue 所需的剩余周额度下限百分比（默认 5%，低于该值时自动停下汇报）。',
        },
        return_reply: {
          type: 'boolean',
          description: '是否开启结构化结果回传模式（默认 false）：自动附带随机标题回传标记，完成后只读查询本地 Skydive SQLite 任务库并提取经过核验的 replyText 与 replyMatched。',
        },
        capture_after: {
          type: 'boolean',
          description: '完成后是否截取顶栏核验截图，默认 false。',
        },
      },
    },
  },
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
    description: '【最省额度首选】向 Codex Skydive 的 Control computer 输入框发送文本指令并提交执行（支持中文/英文/多行；仅在执行任务时消耗额度，不开启实时语音+录屏监听）。',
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
    name: 'skydive_listen_and_send',
    description: '【零额度监听语音首选】通过本机麦克风 VAD 自动录音（或读取本地音频文件）→ 100% 本地离线语音转文字（faster-whisper / whisper / funasr / Windows SAPI）→ 自动走 skydive_send_text 提交给 Skydive。全程不开启 Skydive 原生 Listening 实时流，监听和停顿阶段 0 Codex 额度消耗！',
    inputSchema: {
      type: 'object',
      required: [],
      additionalProperties: false,
      properties: {
        audio_file: {
          type: 'string',
          description: '可选：直接转写并提交指定的本地音频文件（.wav/.mp3 等）；留空则使用本机麦克风 VAD 录音。',
        },
        input_device: {
          type: 'string',
          description: '可选：指定本机麦克风设备序号或名称子串。',
        },
        language: {
          type: 'string',
          description: '识别语言（默认 "zh-CN"，英文可传 "en-US"）。',
        },
        stt_engine: {
          type: 'string',
          enum: ['auto', 'faster_whisper', 'whisper', 'funasr', 'windows_sapi'],
          description: '本地离线 STT 引擎，默认 auto（优先 faster_whisper / whisper，无则零依赖回退 windows_sapi）。',
        },
        stt_model: {
          type: 'string',
          description: '可选：指定本地模型名称或路径（如 faster-whisper 的 base/small/large-v3-turbo）。',
        },
        max_wait_sec: {
          type: 'number',
          description: '等待人声开始的最长秒数（默认 10）。',
        },
        max_record_sec: {
          type: 'number',
          description: '说话开始后的最长录音秒数（默认 20）。',
        },
        silence_sec: {
          type: 'number',
          description: '说完后静音多少秒自动截停（默认 1.2）。',
        },
        submit: {
          type: 'boolean',
          description: '识别出文字后是否直接按 Enter 提交，默认 true；传 false 仅填入草稿供确认。',
        },
        reopen_on_complete: {
          type: 'boolean',
          description: '是否使用 Ctrl+Enter 提交，默认 false。',
        },
        wait_sec: {
          type: 'number',
          description: '可选：提交后等待 Skydive 执行完成的最长秒数，默认 0。',
        },
      },
    },
  },
  {
    name: 'skydive_voice_control',
    description: '控制 Codex Skydive 原生麦克风按钮。⚠️ 高额度警告：开启原生 Mic（"Speak to Skydive, Share your screen"）会立刻建立 OpenAI Realtime 实时语音+录屏流，挂在 Listening 状态也会持续消耗 Codex Weekly Limit！默认拦截 start/toggle，仅在用户明确要求原生 Realtime 语音并传入 allow_realtime_quota=true 时放行（日常语音请优先用 0 额度监听的 skydive_listen_and_send）。stop 随时允许无需确认。',
    inputSchema: {
      type: 'object',
      required: ['action'],
      additionalProperties: false,
      properties: {
        action: {
          type: 'string',
          enum: ['start', 'stop', 'toggle', 'expand'],
          description: '动作：stop（随时可用，彻底关闭语音会话）、start/toggle/expand（需显式 allow_realtime_quota=true）。',
        },
        allow_realtime_quota: {
          type: 'boolean',
          description: '防烧额度保护开关：设为 true 才允许开启 Skydive 原生 Realtime 语音+录屏监听，默认 false。',
        },
      },
    },
  },
  {
    name: 'skydive_speak_command',
    description: '通过 TTS 合成语音（或音频文件）经虚拟麦喂给 Skydive 原生麦克风。⚠️ 会短暂打开 Skydive Realtime 语音流并消耗额度（已有文本时请优先用 skydive_send_text！）；需显式传 allow_realtime_quota=true，且默认播完后在 finally 中强制自动关闭麦克风防止持续烧额度。',
    inputSchema: {
      type: 'object',
      required: [],
      additionalProperties: false,
      properties: {
        text: {
          type: 'string',
          description: '要合成语音喂给 Skydive 的指令文本（与 audio_file 二选一）。',
        },
        audio_file: {
          type: 'string',
          description: '要喂给 Skydive 的本地音频文件路径（与 text 二选一）。',
        },
        voice: {
          type: 'string',
          description: '可选：覆盖 TTS 发音人（默认离线 SAPI 中文 Microsoft Huihui Desktop / 英文 Microsoft Zira Desktop）。',
        },
        tts_engine: {
          type: 'string',
          enum: ['auto', 'sapi', 'edge_tts'],
          description: '可选：TTS 引擎，默认 auto（Windows 离线 SAPI）。',
        },
        rate: {
          type: 'string',
          description: '可选：语速调节，如 "+0%"、"+10%"、"-10%"。',
        },
        audio_mode: {
          type: 'string',
          enum: ['auto', 'virtual_cable', 'acoustic'],
          description: '音频路由模式：auto（默认，仅虚拟环回线静默直喂，无则拒绝外放）、virtual_cable、acoustic。',
        },
        output_device: {
          type: 'string',
          description: '可选：显式指定 sounddevice 输出设备序号或名称子串。',
        },
        keep_mic_open: {
          type: 'boolean',
          description: '播报完后是否保持麦克风开启，默认 false（强烈建议保持 false 自动关麦以免持续扣额度）。',
        },
        allow_realtime_quota: {
          type: 'boolean',
          description: '防烧额度保护开关：必须显式传 true 才允许开启 Skydive 原生 Realtime 语音会话，默认 false。',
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
    description: '立即停止当前正在运行的 Codex Skydive 任务或 Listening 语音会话（点击 Stop Skydive 或发送官方双击 Esc），可选同时隐藏输入条。',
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
    description: '列出本机 WASAPI/MME 音频输入输出设备、虚拟环回声卡（VB-Cable）状态、以及本地零额度离线 STT 引擎可用情况。',
    inputSchema: {
      type: 'object',
      required: [],
      additionalProperties: false,
      properties: {},
    },
  },
  {
    name: 'skydive_task_history',
    description: '【零额度 · 无需 UAC/UIA】只读读取官方 Skydive 本地 primary.sqlite3 任务数据库，返回最近任务的 taskId、submissionId、state、title、request、耗时与步骤计数（绝不解密 ciphertext 或读取凭据）。',
    inputSchema: {
      type: 'object',
      required: [],
      additionalProperties: false,
      properties: {
        limit: {
          type: 'number',
          description: '返回最近任务条数（1–100，默认 10）。',
        },
      },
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
    case 'skydive_run_task': {
      if (typeof args.text !== 'string' || !args.text.length)
        throw new Error('Parameter "text" must be a non-empty string.')
      const a = ['run-task', '--text', args.text]
      if (typeof args.timeout_sec === 'number' && args.timeout_sec > 0) a.push('--timeout-sec', String(args.timeout_sec))
      if (args.auto_stop_on_timeout === false) a.push('--no-auto-stop')
      if (args.stop_if_busy) a.push('--stop-if-busy')
      if (args.auto_continue_usage_pause === false) a.push('--no-auto-continue-usage-pause')
      if (typeof args.min_weekly_limit_pct === 'number' && args.min_weekly_limit_pct >= 0) a.push('--min-weekly-limit-pct', String(Math.floor(args.min_weekly_limit_pct)))
      if (args.return_reply) a.push('--return-reply')
      if (args.capture_after) a.push('--capture-after')
      return a
    }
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
    case 'skydive_listen_and_send': {
      const a = ['listen-send']
      if (typeof args.audio_file === 'string' && args.audio_file.length > 0) a.push('--audio-file', args.audio_file)
      if (typeof args.input_device === 'string' && args.input_device.length > 0) a.push('--input-device', args.input_device)
      if (typeof args.language === 'string' && args.language.length > 0) a.push('--language', args.language)
      if (typeof args.stt_engine === 'string' && args.stt_engine.length > 0) a.push('--stt-engine', args.stt_engine)
      if (typeof args.stt_model === 'string' && args.stt_model.length > 0) a.push('--stt-model', args.stt_model)
      if (typeof args.max_wait_sec === 'number') a.push('--max-wait-sec', String(args.max_wait_sec))
      if (typeof args.max_record_sec === 'number') a.push('--max-record-sec', String(args.max_record_sec))
      if (typeof args.silence_sec === 'number') a.push('--silence-sec', String(args.silence_sec))
      if (args.submit === false) a.push('--no-submit')
      if (args.reopen_on_complete) a.push('--reopen-on-complete')
      if (typeof args.wait_sec === 'number' && args.wait_sec > 0) a.push('--wait-sec', String(args.wait_sec))
      return a
    }
    case 'skydive_voice_control': {
      const a = ['voice', '--action', String(args.action || 'stop')]
      if (args.allow_realtime_quota) a.push('--allow-realtime-quota')
      return a
    }
    case 'skydive_speak_command': {
      const a = ['speak']
      if (typeof args.text === 'string' && args.text.length > 0) a.push('--text', args.text)
      if (typeof args.audio_file === 'string' && args.audio_file.length > 0) a.push('--audio-file', args.audio_file)
      if (typeof args.voice === 'string' && args.voice.length > 0) a.push('--voice', args.voice)
      if (typeof args.tts_engine === 'string' && args.tts_engine.length > 0) a.push('--tts-engine', args.tts_engine)
      if (typeof args.rate === 'string' && args.rate.length > 0) a.push('--rate', args.rate)
      if (typeof args.audio_mode === 'string' && args.audio_mode.length > 0) a.push('--audio-mode', args.audio_mode)
      if (typeof args.output_device === 'string' && args.output_device.length > 0) a.push('--output-device', args.output_device)
      if (args.keep_mic_open) a.push('--keep-mic-open')
      if (args.allow_realtime_quota) a.push('--allow-realtime-quota')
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
    case 'skydive_task_history': {
      const a = ['history']
      if (typeof args.limit === 'number' && args.limit > 0) a.push('--limit', String(Math.floor(args.limit)))
      return a
    }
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
