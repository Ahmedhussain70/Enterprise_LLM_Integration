import React, { useEffect, useRef, useState } from 'react';
import { ChatLayout } from '../../layouts/ChatLayout';
import { ContextBar } from '../../components/chat/ContextBar';
import { ChatWelcome } from '../../components/chat/ChatWelcome';
import { ChatMessage } from '../../components/chat/ChatMessage';
import { LoadingBubble } from '../../components/chat/LoadingBubble';
import { ChatComposer } from '../../components/chat/ChatComposer';
import { useChat } from '../../hooks/useChat';
import { useHealth } from '../../hooks/useHealth';
import './Chat.css';

export function ChatPage() {
  const {
    messages,
    conversationId,
    contextChips,
    lang,
    isBusy,
    isClearingCache,
    sendQuestion,
    startNewChat,
    clearCache,
  } = useChat();
  const { status, label } = useHealth(lang, true);
  const [draft, setDraft] = useState('');
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isBusy]);

  const handleSend = () => {
    const q = draft.trim();
    if (!q || isBusy) return;
    setDraft('');
    sendQuestion(q);
  };

  return (
    <ChatLayout
      healthStatus={status}
      healthLabel={label}
      onClearCache={clearCache}
      isClearingCache={isClearingCache}
      onNewChat={startNewChat}
    >
      <ContextBar conversationId={conversationId} chips={contextChips} lang={lang} />

      <main className="chat-messages" aria-live="polite">
        {messages.length === 0 ? (
          <ChatWelcome onSelectPrompt={(q) => sendQuestion(q)} />
        ) : (
          messages.map((msg) => <ChatMessage key={msg.id} message={msg} />)
        )}
        {isBusy && <LoadingBubble lang={lang} />}
        <div ref={endRef} />
      </main>

      <ChatComposer
        value={draft}
        onChange={setDraft}
        onSubmit={handleSend}
        isBusy={isBusy}
        lang={lang}
      />
    </ChatLayout>
  );
}
