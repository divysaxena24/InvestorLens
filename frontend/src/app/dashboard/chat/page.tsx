"use client"

import React, { useCallback, useEffect, useRef, useState } from "react"
import Link from "next/link"
import { useAuth } from "@clerk/nextjs"
import {
  AlertCircle,
  ArrowLeft,
  ChevronDown,
  ChevronRight,
  FileText,
  Loader2,
  MessageSquare,
  Plus,
  RefreshCw,
  Send,
} from "lucide-react"

import {
  createConversation,
  getConversations,
  getDocuments,
  getMessages,
  sendMessage,
  type Citation,
  type Conversation,
  type Document,
  type Message,
} from "@/lib/chat-api"

function renderInlineMarkdown(text: string): React.ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-foreground">
          {part.slice(2, -2)}
        </strong>
      )
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={idx}
          className="rounded bg-muted px-1 py-0.5 font-mono text-xs"
        >
          {part.slice(1, -1)}
        </code>
      )
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>
  })
}

function FormattedAssistantMessage({ content }: { content: string }) {
  const lines = content.split(/\r?\n/)

  return (
    <div className="space-y-1.5 text-sm leading-relaxed tabular-nums text-foreground">
      {lines.map((line, index) => {
        const trimmed = line.trim()
        if (!trimmed) {
          return <div key={index} className="h-1" />
        }

        if (/^#{1,3}\s+/.test(trimmed)) {
          return (
            <p key={index} className="pt-1 text-sm font-semibold">
              {renderInlineMarkdown(trimmed.replace(/^#{1,3}\s+/, ""))}
            </p>
          )
        }

        if (/^[-*•]\s+/.test(trimmed)) {
          return (
            <div key={index} className="flex gap-2 pl-1">
              <span className="mt-2 size-1 shrink-0 rounded-full bg-muted-foreground" />
              <span className="flex-1">
                {renderInlineMarkdown(trimmed.replace(/^[-*•]\s+/, ""))}
              </span>
            </div>
          )
        }

        const numMatch = trimmed.match(/^(\d+\.)\s+(.*)$/)
        if (numMatch) {
          return (
            <div key={index} className="flex gap-2 pl-1">
              <span className="shrink-0 font-medium text-muted-foreground">
                {numMatch[1]}
              </span>
              <span className="flex-1">{renderInlineMarkdown(numMatch[2])}</span>
            </div>
          )
        }

        return <p key={index}>{renderInlineMarkdown(trimmed)}</p>
      })}
    </div>
  )
}

function CollapsibleSources({ citations }: { citations: Citation[] }) {
  const [open, setOpen] = useState(false)

  return (
    <div className="pt-1">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="inline-flex items-center gap-1 rounded border border-border bg-card px-2 py-1 text-[0.6875rem] font-medium text-muted-foreground transition-colors hover:bg-muted/50 hover:text-foreground"
      >
        {open ? (
          <ChevronDown className="size-3" />
        ) : (
          <ChevronRight className="size-3" />
        )}
        <span className="tabular-nums">Sources ({citations.length})</span>
      </button>

      {open && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {citations.map((citation, index) => (
            <span
              key={`${citation.source_id}-${index}`}
              className="inline-flex items-center gap-1.5 rounded border border-border bg-card px-2 py-1 text-[0.6875rem] tabular-nums text-muted-foreground"
            >
              <span className="font-semibold text-foreground">
                [{citation.source_id}]
              </span>
              {citation.section && (
                <span className="max-w-[160px] truncate">
                  {citation.section}
                </span>
              )}
              <span>
                p.{citation.page_start}
                {citation.page_end !== citation.page_start
                  ? `–${citation.page_end}`
                  : ""}
              </span>
              {citation.printed_page != null && (
                <span className="text-muted-foreground/70">
                  (doc p.{citation.printed_page})
                </span>
              )}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

export default function ChatPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth()

  const [documents, setDocuments] = useState<Document[]>([])
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [messages, setMessages] = useState<Message[]>([])

  const [selectedDocumentId, setSelectedDocumentId] = useState("")
  const [activeConversationId, setActiveConversationId] = useState("")

  const [question, setQuestion] = useState("")
  const [loading, setLoading] = useState(true)
  const [sending, setSending] = useState(false)
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState("")

  const messagesEndRef = useRef<HTMLDivElement>(null)

  const processedDocuments = documents.filter(
    (document) => document.status === "processed"
  )

  const loadWorkspace = useCallback(async () => {
    try {
      setLoading(true)
      setError("")

      const [documentData, conversationData] = await Promise.all([
        getDocuments(getToken),
        getConversations(getToken),
      ])

      setDocuments(documentData)
      setConversations(conversationData)

      const firstProcessed = documentData.find(
        (document) => document.status === "processed"
      )

      if (firstProcessed) {
        setSelectedDocumentId((current) => current || firstProcessed.id)
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load chat workspace."
      )
    } finally {
      setLoading(false)
    }
  }, [getToken])

  useEffect(() => {
    if (isLoaded && isSignedIn) {
      void Promise.resolve().then(() => loadWorkspace())
    }
  }, [isLoaded, isSignedIn, loadWorkspace])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages])

  const selectConversation = async (conversation: Conversation) => {
    try {
      setError("")
      setActiveConversationId(conversation.id)
      setSelectedDocumentId(conversation.document_id)
      setMessages([])

      const history = await getMessages(getToken, conversation.id)
      setMessages(history)
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load conversation."
      )
    }
  }

  const startConversation = async () => {
    if (!selectedDocumentId) {
      setError("Select a processed document first.")
      return
    }

    try {
      setCreating(true)
      setError("")

      const conversation = await createConversation(
        getToken,
        selectedDocumentId
      )

      setConversations((current) => [conversation, ...current])
      setActiveConversationId(conversation.id)
      setMessages([])
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to create conversation."
      )
    } finally {
      setCreating(false)
    }
  }

  const handleSend = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()

    const content = question.trim()

    if (!content || sending) return

    if (!activeConversationId) {
      setError("Start a new conversation before sending a question.")
      return
    }

    if (content.length > 20000) {
      setError("Question cannot exceed 20,000 characters.")
      return
    }

    const temporaryUserMessage: Message = {
      id: `temp-${Date.now()}`,
      conversation_id: activeConversationId,
      role: "user",
      content,
      citations: null,
      created_at: new Date().toISOString(),
    }

    setMessages((current) => [...current, temporaryUserMessage])
    setQuestion("")
    setSending(true)
    setError("")

    try {
      const answer = await sendMessage(
        getToken,
        activeConversationId,
        content
      )

      setMessages((current) => [...current, answer])

      const updatedConversations = await getConversations(getToken)
      setConversations(updatedConversations)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to generate a response."
      )

      try {
        const history = await getMessages(getToken, activeConversationId)
        setMessages(history)
      } catch {
        // Preserve visible question if history reload fails.
      }
    } finally {
      setSending(false)
    }
  }

  if (!isLoaded || loading) {
    return (
      <div className="flex h-screen items-center justify-center bg-muted/30">
        <Loader2 className="size-5 animate-spin text-muted-foreground" />
      </div>
    )
  }

  if (!isSignedIn) return null

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-muted/30 text-foreground">
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-card px-4 sm:px-6">
        <div className="flex items-center gap-3">
          <Link
            href="/dashboard"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="size-3.5" />
            Overview
          </Link>
          <span className="text-border">/</span>
          <h1 className="text-sm font-semibold tracking-tight">Chat</h1>
        </div>

        <button
          type="button"
          onClick={() => void loadWorkspace()}
          className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-card px-2.5 text-xs font-medium text-muted-foreground hover:bg-muted/50 hover:text-foreground"
        >
          <RefreshCw className="size-3.5" />
          Refresh
        </button>
      </header>

      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <aside className="flex w-full shrink-0 flex-col border-b border-border bg-card md:w-72 md:border-r md:border-b-0">
          <div className="space-y-2.5 border-b border-border p-3.5">
            <div className="flex items-center justify-between">
              <span className="text-[0.6875rem] font-medium uppercase tracking-wider text-muted-foreground">
                Report
              </span>
              <FileText className="size-3.5 text-muted-foreground" />
            </div>

            <select
              value={selectedDocumentId}
              onChange={(event) => {
                setSelectedDocumentId(event.target.value)
                setActiveConversationId("")
                setMessages([])
              }}
              className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs outline-none focus:border-foreground/40"
            >
              <option value="">Select processed report</option>
              {processedDocuments.map((document) => (
                <option key={document.id} value={document.id}>
                  {document.company_name || document.filename}
                  {document.report_period
                    ? ` (${document.report_period})`
                    : ""}
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={() => void startConversation()}
              disabled={!selectedDocumentId || creating}
              className="flex h-8 w-full items-center justify-center gap-1.5 rounded-md bg-foreground px-3 text-xs font-medium text-background transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {creating ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <Plus className="size-3.5" />
              )}
              New Chat
            </button>
          </div>

          <div className="flex items-center justify-between px-3.5 pb-1.5 pt-3">
            <span className="text-[0.6875rem] font-medium uppercase tracking-wider text-muted-foreground">
              History
            </span>
            <span className="text-[0.6875rem] tabular-nums text-muted-foreground">
              {conversations.length}
            </span>
          </div>

          <div className="max-h-40 flex-1 space-y-0.5 overflow-y-auto px-2 pb-2 md:max-h-none">
            {conversations.length === 0 ? (
              <p className="px-2 py-4 text-center text-xs text-muted-foreground">
                No conversations.
              </p>
            ) : (
              conversations.map((conversation) => (
                <button
                  key={conversation.id}
                  type="button"
                  onClick={() => void selectConversation(conversation)}
                  className={`flex w-full items-start gap-2 rounded-md px-2.5 py-2 text-left transition-colors ${
                    activeConversationId === conversation.id
                      ? "bg-muted text-foreground"
                      : "text-muted-foreground hover:bg-muted/50 hover:text-foreground"
                  }`}
                >
                  <MessageSquare className="mt-0.5 size-3.5 shrink-0" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-xs font-medium">
                      {conversation.title}
                    </span>
                    <span className="block text-[0.625rem] tabular-nums text-muted-foreground">
                      {new Date(conversation.updated_at).toLocaleDateString()}
                    </span>
                  </span>
                </button>
              ))
            )}
          </div>
        </aside>

        <main className="flex min-h-0 flex-1 flex-col">
          {error && (
            <div
              role="alert"
              className="mx-4 mt-3 flex items-center justify-between gap-2 rounded-md border border-rose-500/20 bg-rose-500/5 px-3 py-2 text-xs text-rose-700 dark:text-rose-400 sm:mx-6"
            >
              <div className="flex items-center gap-2">
                <AlertCircle className="size-3.5 shrink-0" />
                <span>{error}</span>
              </div>
              <button
                type="button"
                onClick={() => void loadWorkspace()}
                className="rounded border border-border bg-card px-2 py-0.5 text-[0.6875rem] font-medium text-foreground hover:bg-muted/50"
              >
                Retry
              </button>
            </div>
          )}

          <div className="flex-1 space-y-5 overflow-y-auto px-4 py-5 sm:px-8">
            {messages.length === 0 ? (
              <div className="flex h-full min-h-[240px] flex-col items-center justify-center text-center">
                <p className="text-sm font-medium text-foreground">
                  {activeConversationId
                    ? "Ask a question about this report."
                    : "Select a report and start a new chat."}
                </p>
                {activeConversationId && (
                  <div className="mt-3 flex flex-wrap justify-center gap-1.5">
                    {[
                      "What was reported revenue?",
                      "Summarize profitability & margins.",
                      "Key financial risks?",
                    ].map((suggestion) => (
                      <button
                        key={suggestion}
                        type="button"
                        onClick={() => setQuestion(suggestion)}
                        className="rounded-md border border-border bg-card px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:bg-muted/60 hover:text-foreground"
                      >
                        {suggestion}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="mx-auto max-w-3xl space-y-5">
                {messages.map((message) => (
                  <div
                    key={message.id}
                    className={`flex ${
                      message.role === "user" ? "justify-end" : "justify-start"
                    }`}
                  >
                    {message.role === "user" ? (
                      <div className="max-w-[80%] rounded-lg bg-foreground px-3.5 py-2 text-sm text-background">
                        <p className="whitespace-pre-wrap break-words">
                          {message.content}
                        </p>
                      </div>
                    ) : (
                      <div className="w-full space-y-2 rounded-md border border-border bg-card px-4 py-3.5">
                        <FormattedAssistantMessage content={message.content} />
                        {message.citations && message.citations.length > 0 && (
                          <CollapsibleSources citations={message.citations} />
                        )}
                      </div>
                    )}
                  </div>
                ))}

                {sending && (
                  <div className="flex items-center gap-2 text-xs text-muted-foreground">
                    <Loader2 className="size-3.5 animate-spin" />
                    <span>Retrieving evidence...</span>
                  </div>
                )}
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          <form
            onSubmit={handleSend}
            className="shrink-0 border-t border-border bg-card px-4 py-3 sm:px-6"
          >
            <div className="mx-auto flex max-w-3xl items-end gap-2 rounded-md border border-border bg-background p-1.5 focus-within:border-foreground/40">
              <textarea
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault()
                    event.currentTarget.form?.requestSubmit()
                  }
                }}
                placeholder="Ask a financial question..."
                maxLength={20000}
                rows={1}
                disabled={!activeConversationId || sending}
                className="max-h-32 min-h-9 flex-1 resize-none bg-transparent px-2 py-1.5 text-sm outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed"
              />

              <button
                type="submit"
                disabled={!question.trim() || !activeConversationId || sending}
                aria-label="Send message"
                className="flex size-9 shrink-0 items-center justify-center rounded bg-foreground text-background transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {sending ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : (
                  <Send className="size-3.5" />
                )}
              </button>
            </div>
          </form>
        </main>
      </div>
    </div>
  )
}
