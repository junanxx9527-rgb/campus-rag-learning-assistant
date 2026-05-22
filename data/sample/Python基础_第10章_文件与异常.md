# 第10章 文件操作与异常处理

## 10.1 文件读写
使用 open(路径, 模式, encoding) 打开文件，常见模式：'r' 读、'w' 写（覆盖）、'a' 追加。推荐使用 with 上下文管理器：`with open('a.txt', 'r', encoding='utf-8') as f:`，可在代码块结束后自动关闭文件，避免资源泄漏。读取方法包括 read()、readline()、readlines()。处理中文时务必指定 encoding='utf-8'，否则可能出现乱码或 UnicodeDecodeError。

## 10.2 异常处理机制
异常处理使用 try / except / else / finally。try 块中放可能出错的代码，except 捕获并处理指定类型的异常，finally 块无论是否异常都会执行，常用于释放资源。可以捕获具体异常类型如 ValueError、KeyError、ZeroDivisionError，应避免使用裸 except 捕获所有异常而掩盖真正的错误。

## 10.3 主动抛出异常
使用 raise 主动抛出异常，例如 `raise ValueError("参数不合法")`。在编写函数时，对非法输入主动抛出异常有助于尽早暴露问题。

## 10.4 常见易错点
1. 忘记关闭文件：未使用 with 且未调用 close()，可能导致数据未写入磁盘。
2. 编码问题：未指定 encoding 导致中文乱码。
3. 异常类型过宽：用 except Exception 吞掉所有异常，掩盖了真正的逻辑错误，难以排查。
4. 在 finally 中 return 会覆盖 try 中的返回值，属于隐蔽的逻辑错误。
