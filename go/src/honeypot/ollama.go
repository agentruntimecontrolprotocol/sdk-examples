package honeypot

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"time"
)

// OllamaClient is a tiny client for the Ollama HTTP /api/chat endpoint.
type OllamaClient struct {
	URL   string
	Model string
	HTTP  *http.Client
}

// NewOllamaClient constructs a client with sensible defaults.
func NewOllamaClient(url, model string) *OllamaClient {
	if url == "" {
		url = "http://ollama:11434"
	}
	if model == "" {
		model = "qwen2.5:1.5b-instruct"
	}
	return &OllamaClient{
		URL:   url,
		Model: model,
		HTTP:  &http.Client{Timeout: 90 * time.Second},
	}
}

type chatMessage struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}

type chatRequest struct {
	Model    string        `json:"model"`
	Stream   bool          `json:"stream"`
	Messages []chatMessage `json:"messages"`
	Options  any           `json:"options,omitempty"`
}

type chatResponse struct {
	Message         chatMessage `json:"message"`
	PromptEvalCount int         `json:"prompt_eval_count"`
	EvalCount       int         `json:"eval_count"`
	Done            bool        `json:"done"`
}

// Usage is the per-call token accounting result.
type Usage struct {
	PromptTokens int
	OutputTokens int
	USD          float64
}

// Chat sends a single non-streaming chat request and returns the
// model's text plus a Usage estimate. The USD figure uses placeholder
// per-Mtok rates ($0.50 in / $1.50 out) consistent with the README
// budget arithmetic.
func (c *OllamaClient) Chat(ctx context.Context, system, user string, maxTokens int) (string, Usage, error) {
	req := chatRequest{
		Model:  c.Model,
		Stream: false,
		Messages: []chatMessage{
			{Role: "system", Content: system},
			{Role: "user", Content: user},
		},
	}
	if maxTokens > 0 {
		req.Options = map[string]any{"num_predict": maxTokens}
	}
	body, err := json.Marshal(req)
	if err != nil {
		return "", Usage{}, err
	}
	httpReq, err := http.NewRequestWithContext(ctx, http.MethodPost, c.URL+"/api/chat", bytes.NewReader(body))
	if err != nil {
		return "", Usage{}, err
	}
	httpReq.Header.Set("Content-Type", "application/json")
	resp, err := c.HTTP.Do(httpReq)
	if err != nil {
		return "", Usage{}, err
	}
	defer resp.Body.Close()
	raw, err := io.ReadAll(resp.Body)
	if err != nil {
		return "", Usage{}, err
	}
	if resp.StatusCode/100 != 2 {
		return "", Usage{}, fmt.Errorf("ollama: %s: %s", resp.Status, raw)
	}
	var dec chatResponse
	if err := json.Unmarshal(raw, &dec); err != nil {
		return "", Usage{}, fmt.Errorf("ollama decode: %w (body=%q)", err, raw)
	}
	usage := Usage{
		PromptTokens: dec.PromptEvalCount,
		OutputTokens: dec.EvalCount,
		USD:          (float64(dec.PromptEvalCount)*0.50 + float64(dec.EvalCount)*1.50) / 1_000_000,
	}
	return dec.Message.Content, usage, nil
}
