document.addEventListener('DOMContentLoaded', () => {
    const messageInput = document.getElementById('messageInput');
    const sendBtn = document.getElementById('sendBtn');
    const chatMessages = document.getElementById('chatMessages');
    const API_URL = 'http://localhost:8000/chat';

    // 自动调整 textarea 高度
    messageInput.addEventListener('input', function() {
        this.style.height = 'auto';
        this.style.height = (this.scrollHeight) + 'px';
        toggleSendButton();
    });

    // 监听发送按钮点击
    sendBtn.addEventListener('click', sendMessage);

    // 监听回车键发送 (Shift+Enter 换行)
    messageInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });

    function toggleSendButton() {
        const text = messageInput.value.trim();
        if (text.length > 0) {
            sendBtn.removeAttribute('disabled');
        } else {
            sendBtn.setAttribute('disabled', 'true');
        }
    }

    // 初始化按钮状态
    toggleSendButton();

    async function sendMessage() {
        const text = messageInput.value.trim();
        if (!text) return;

        // 1. 立即在界面显示用户发送的消息
        addMessage(text, 'user');

        // 2. 清空输入框并重置高度
        messageInput.value = '';
        messageInput.style.height = 'auto';
        toggleSendButton();

        // 3. 添加 loading 状态
        const loadingId = addMessage('正在规划任务...', 'loading');

        try {
            const response = await fetch(API_URL, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ message: text })
            });

            if (!response.ok) {
                throw new Error('Network response was not ok');
            }

            // 处理流式响应
            const reader = response.body.getReader();
            const decoder = new TextDecoder();
            let buffer = '';
            let currentTodoListId = null;

            while (true) {
                const { done, value } = await reader.read();
                if (done) break;

                buffer += decoder.decode(value, { stream: true });
                const lines = buffer.split('\n');
                buffer = lines.pop(); // 保留最后一个可能不完整的行

                for (const line of lines) {
                    if (!line.trim()) continue;
                    try {
                        const data = JSON.parse(line);
                        handleStreamEvent(data, loadingId, currentTodoListId, (newId) => currentTodoListId = newId);
                    } catch (e) {
                        console.error('Parse error:', e, line);
                    }
                }
            }

        } catch (error) {
            console.error('Error:', error);
            removeMessage(loadingId);
            addMessage('Error: 无法连接到服务器', 'system');
        }
    }

    function handleStreamEvent(data, loadingId, currentTodoListId, setTodoListId) {
        // 如果收到任何有效数据，先移除 loading 状态
        if (data.type !== 'status') {
            removeMessage(loadingId);
        }

        switch (data.type) {
            case 'status':
                // 更新 loading 文本
                const loadingEl = document.getElementById(loadingId);
                if (loadingEl) {
                    loadingEl.querySelector('.bubble').textContent = data.content;
                }
                break;

            case 'todos':
                // 创建任务列表
                const listId = createTodoList(data.content);
                setTodoListId(listId);
                break;

            case 'step_start':
                // 标记任务开始
                updateTodoStatus(currentTodoListId, data.index, 'active');
                break;

            case 'step_finish':
                // 标记任务完成
                updateTodoStatus(currentTodoListId, data.index, 'done');
                break;

            case 'answer':
                // 显示最终回答
                addMessage(data.content, 'system');
                break;
            
            case 'error':
                addMessage('Error: ' + data.content, 'system');
                break;
        }
    }

    function createTodoList(todos) {
        const id = 'todo-' + Date.now();
        const container = document.createElement('div');
        container.id = id;
        container.classList.add('message', 'system');
        
        let html = `
            <div class="todo-list-container">
                <div class="todo-header">执行计划</div>
        `;
        
        todos.forEach((todo, index) => {
            html += `
                <div class="todo-item" data-index="${index}">
                    <div class="todo-checkbox">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">
                            <polyline points="20 6 9 17 4 12"></polyline>
                        </svg>
                    </div>
                    <span>${todo}</span>
                </div>
            `;
        });
        
        html += `</div>`;
        container.innerHTML = html;
        chatMessages.appendChild(container);
        scrollToBottom();
        return id;
    }

    function updateTodoStatus(listId, index, status) {
        const list = document.getElementById(listId);
        if (!list) return;

        const item = list.querySelector(`.todo-item[data-index="${index}"]`);
        if (item) {
            // 移除所有状态类
            item.classList.remove('active', 'done');
            // 添加新状态
            item.classList.add(status);
        }
    }

    function removeMessage(id) {
        const element = document.getElementById(id);
        if (element) {
            element.remove();
        }
    }

    function addMessage(text, type) {
        const messageDiv = document.createElement('div');
        messageDiv.classList.add('message', type);
        
        const id = 'msg-' + Date.now() + '-' + Math.random().toString(36).substr(2, 9);
        messageDiv.id = id;
        
        const bubbleDiv = document.createElement('div');
        bubbleDiv.classList.add('bubble');
        // 处理换行
        bubbleDiv.innerHTML = text.replace(/\n/g, '<br>');
        
        messageDiv.appendChild(bubbleDiv);
        chatMessages.appendChild(messageDiv);
        
        scrollToBottom();

        return id;
    }

    function scrollToBottom() {
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }
});
