'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { useTheme } from 'next-themes';
import { apiUrl } from '../lib/api';

type Message = { id: string; role: 'user' | 'bot'; text: string; time: number };
type Thread = { id: string; title: string; updatedAt: number; messages: Message[] };

function useThreads() {
  const [threads, setThreads] = useState<Thread[]>(() => {
    if (typeof window === 'undefined') return [];
    const raw = localStorage.getItem('threads');
    return raw ? JSON.parse(raw) : [];
  });
  useEffect(() => {
    localStorage.setItem('threads', JSON.stringify(threads));
  }, [threads]);
  return { threads, setThreads };
}

export default function Page() {
  const { theme, setTheme } = useTheme();
  const { threads, setThreads } = useThreads();
  const [currentId, setCurrentId] = useState<string>(() => {
    if (threads[0]?.id) return threads[0].id;
    const id = crypto.randomUUID();
    return id;
  });
  const [input, setInput] = useState('');
  const [speaking, setSpeaking] = useState(false);
  const [loading, setLoading] = useState(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!threads.find(t => t.id === currentId)) {
      const t: Thread = {
        id: currentId,
        title: '新的会话',
        updatedAt: Date.now(),
        messages: []
      };
      setThreads(prev => [t, ...prev]);
    }
  }, [currentId, setThreads, threads]);

  const current = useMemo(() => threads.find(t => t.id === currentId), [threads, currentId]);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [current?.messages.length]);

  async function send() {
    const text = input.trim();
    if (!text || loading) return;
    setLoading(true);
    setInput('');
    const userMsg: Message = { id: crypto.randomUUID(), role: 'user', text, time: Date.now() };
    setThreads(prev =>
      prev.map(t => (t.id === currentId ? { ...t, messages: [...t.messages, userMsg], updatedAt: Date.now(), title: t.title === '新的会话' ? text.slice(0, 12) : t.title } : t))
    );
    try {
      const res = await fetch(apiUrl('/chat/respond'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text })
      });
      const data = await res.json();
      const reply = (data?.reply as string) || '我在呢～';
      const botMsg: Message = { id: crypto.randomUUID(), role: 'bot', text: reply, time: Date.now() };
      setThreads(prev =>
        prev.map(t => (t.id === currentId ? { ...t, messages: [...t.messages, botMsg], updatedAt: Date.now() } : t))
      );
      if (speaking && audioRef.current) {
        try {
          const tts = await fetch(apiUrl('/tts/synthesize'), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: reply })
          });
          const tj = await tts.json();
          if (tj?.audio_url) {
            audioRef.current.src = tj.audio_url;
            await audioRef.current.play().catch(() => {});
          }
        } catch {}
      }
    } catch {
      const errMsg: Message = { id: crypto.randomUUID(), role: 'bot', text: '网络有点问题，稍后再试。', time: Date.now() };
      setThreads(prev => prev.map(t => (t.id === currentId ? { ...t, messages: [...t.messages, errMsg] } : t)));
    } finally {
      setLoading(false);
    }
  }

  function newThread() {
    const id = crypto.randomUUID();
    setCurrentId(id);
  }

  function deleteThread(id: string) {
    const idx = threads.findIndex(t => t.id === id);
    const next = threads.filter(t => t.id !== id);
    setThreads(next);
    if (id === currentId) {
      setCurrentId(next[0]?.id || crypto.randomUUID());
    }
  }

  return (
    <div className="h-screen w-screen grid grid-cols-[280px_1fr] grid-rows-[56px_1fr_auto]">
      <header className="col-span-2 row-span-1 flex items-center justify-between px-4 border-b border-gray-200 dark:border-white/10 bg-white/60 dark:bg-[#0b1220]/60 backdrop-blur">
        <div className="flex items-center gap-2">
          <div className="h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_12px] shadow-emerald-400" />
          <div className="font-semibold">站站——超级无敌聪明闲聊小助手</div>
        </div>
        <div className="flex items-center gap-2">
          <button
            className="px-3 py-1.5 text-sm rounded-md border border-gray-300 dark:border-white/10 hover:bg-gray-100 dark:hover:bg-white/10"
            onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
          >
            {theme === 'dark' ? '浅色' : '深色'}
          </button>
          <button
            className="px-3 py-1.5 text-sm rounded-md border border-gray-300 dark:border-white/10 hover:bg-gray-100 dark:hover:bg-white/10"
            onClick={newThread}
          >
            新建会话
          </button>
        </div>
      </header>

      <aside className="row-span-2 border-r border-gray-200 dark:border-white/10 bg-gray-50 dark:bg-[#0a0f1a]">
        <div className="p-3">
          <input
            className="w-full px-3 py-2 rounded-md border border-gray-300 dark:border-white/10 bg-white dark:bg-[#0b1220] outline-none"
            placeholder="搜索历史"
          />
        </div>
        <div className="overflow-y-auto h-[calc(100%-56px-56px)]">
          {threads.map(t => (
            <div
              key={t.id}
              className={`px-3 py-2 cursor-pointer flex items-center justify-between hover:bg-gray-100 dark:hover:bg-white/5 ${currentId === t.id ? 'bg-gray-100 dark:bg-white/10' : ''}`}
              onClick={() => setCurrentId(t.id)}
            >
              <div className="text-sm truncate">{t.title || '无标题'}</div>
              <button
                className="text-xs px-2 py-1 rounded border border-gray-300 dark:border-white/10 hover:bg-gray-200 dark:hover:bg-white/10"
                onClick={(e) => {
                  e.stopPropagation();
                  deleteThread(t.id);
                }}
              >
                删除
              </button>
            </div>
          ))}
        </div>
        <div className="p-3 text-xs text-gray-500 dark:text-gray-400">共 {threads.length} 条会话</div>
      </aside>

      <main className="bg-white dark:bg-[#0b1220]">
        <div ref={scrollRef} className="h-[calc(100vh-56px-72px)] overflow-y-auto p-4 flex flex-col gap-3 bg-gradient-to-b from-black/[0.02] to-black/[0.01] dark:from-white/[0.02] dark:to-white/[0.01]">
          {current?.messages.map(m => (
            <div
              key={m.id}
              className={`max-w-[75%] px-4 py-2 rounded-xl ${m.role === 'user' ? 'self-end bg-brand text-white rounded-br-md' : 'self-start bg-gray-100 dark:bg-[#1f2937] rounded-bl-md'}`}
            >
              <div className="whitespace-pre-wrap break-words">{m.text}</div>
            </div>
          ))}
          {!current?.messages.length && (
            <div className="text-sm text-gray-500 dark:text-gray-400">开始聊天吧～</div>
          )}
        </div>
        <div className="h-[72px] border-t border-gray-200 dark:border-white/10 bg-gray-50 dark:bg-[#0a0f1a] px-4 flex items-center gap-3">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') send();
            }}
            placeholder="说点什么吧…"
            className="flex-1 px-3 py-2 rounded-md border border-gray-300 dark:border-white/10 bg-white dark:bg-[#0b1220] outline-none"
          />
          <label className="text-sm flex items-center gap-2 text-gray-600 dark:text-gray-300">
            <input type="checkbox" checked={speaking} onChange={(e) => setSpeaking(e.target.checked)} />
            朗读
          </label>
          <button
            disabled={loading}
            onClick={send}
            className="px-4 py-2 rounded-md bg-brand text-white disabled:opacity-60"
          >
            {loading ? '发送中…' : '发送'}
          </button>
          <audio ref={audioRef} />
        </div>
      </main>
    </div>
  );
}
