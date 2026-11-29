#include <algorithm>
#include <cerrno>
#include <filesystem>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

#ifdef _WIN32
#define NOMINMAX
#include <windows.h>
#else
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#endif

namespace fs = std::filesystem;

namespace {

std::string json_quote(const std::string& value) {
    std::string result = "\"";
    for (const unsigned char ch : value) {
        if (ch == '"' || ch == '\\') {
            result += '\\';
            result += static_cast<char>(ch);
        } else if (ch == '\n') {
            result += "\\n";
        } else if (ch == '\r') {
            result += "\\r";
        } else if (ch == '\t') {
            result += "\\t";
        } else if (ch >= 0x20) {
            result += static_cast<char>(ch);
        }
    }
    result += '"';
    return result;
}

#ifdef _WIN32
std::wstring widen(const std::string& value) {
    if (value.empty()) return {};
    const int needed = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, value.c_str(), -1, nullptr, 0);
    if (needed <= 0) throw std::runtime_error("Invalid UTF-8 argument.");
    std::wstring result(static_cast<std::size_t>(needed), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, value.c_str(), -1, result.data(), needed);
    result.resize(static_cast<std::size_t>(needed - 1));
    return result;
}

std::wstring quote_arg(const std::wstring& value) {
    if (value.find_first_of(L" \t\n\v\"") == std::wstring::npos && !value.empty()) return value;
    std::wstring result = L"\"";
    std::size_t slashes = 0;
    for (const wchar_t ch : value) {
        if (ch == L'\\') {
            ++slashes;
        } else if (ch == L'"') {
            result.append(slashes * 2 + 1, L'\\');
            result += L'"';
            slashes = 0;
        } else {
            result.append(slashes, L'\\');
            slashes = 0;
            result += ch;
        }
    }
    result.append(slashes * 2, L'\\');
    result += L'"';
    return result;
}
#endif

int execute(const std::vector<std::string>& args) {
    if (args.empty()) return 2;
#ifdef _WIN32
    std::wstring command;
    for (const auto& arg : args) {
        if (!command.empty()) command += L' ';
        command += quote_arg(widen(arg));
    }
    std::vector<wchar_t> mutable_command(command.begin(), command.end());
    mutable_command.push_back(L'\0');
    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION process{};
    if (!CreateProcessW(nullptr, mutable_command.data(), nullptr, nullptr, FALSE,
                        CREATE_NO_WINDOW, nullptr, nullptr, &startup, &process)) {
        return static_cast<int>(GetLastError());
    }
    WaitForSingleObject(process.hProcess, INFINITE);
    DWORD exit_code = 1;
    GetExitCodeProcess(process.hProcess, &exit_code);
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return static_cast<int>(exit_code);
#else
    const pid_t child = fork();
    if (child < 0) return errno ? errno : 1;
    if (child == 0) {
        std::vector<char*> argv;
        argv.reserve(args.size() + 1);
        for (const auto& arg : args) argv.push_back(const_cast<char*>(arg.c_str()));
        argv.push_back(nullptr);
        execvp(argv.front(), argv.data());
        _exit(127);
    }
    int status = 0;
    while (waitpid(child, &status, 0) < 0) {
        if (errno != EINTR) return errno ? errno : 1;
    }
    if (WIFEXITED(status)) return WEXITSTATUS(status);
    if (WIFSIGNALED(status)) return 128 + WTERMSIG(status);
    return 1;
#endif
}

std::map<std::string, std::string> parse_options(int argc, char** argv, int first) {
    std::map<std::string, std::string> result;
    for (int i = first; i < argc; ++i) {
        const std::string key = argv[i];
        if (key.size() < 3 || key.rfind("--", 0) != 0 || i + 1 >= argc) {
            throw std::runtime_error("Expected --name value argument pairs.");
        }
        if (!result.emplace(key, argv[++i]).second) throw std::runtime_error("Duplicate option: " + key);
    }
    return result;
}

std::string need(const std::map<std::string, std::string>& options, const std::string& key) {
    const auto it = options.find(key);
    if (it == options.end() || it->second.empty()) throw std::runtime_error("Missing option: " + key);
    return it->second;
}

int number(const std::map<std::string, std::string>& options, const std::string& key,
           const int fallback, const int minimum, const int maximum) {
    const auto it = options.find(key);
    if (it == options.end()) return fallback;
    std::size_t used = 0;
    const int value = std::stoi(it->second, &used);
    if (used != it->second.size() || value < minimum || value > maximum) {
        throw std::runtime_error("Invalid numeric option: " + key);
    }
    return value;
}

int validate(const std::map<std::string, std::string>& options) {
    const std::string ffmpeg = need(options, "--ffmpeg");
    const fs::path input = fs::u8path(need(options, "--input"));
    if (!fs::is_regular_file(input)) throw std::runtime_error("Input file does not exist.");
    const int code = execute({ffmpeg, "-hide_banner", "-v", "error", "-i", input.string(),
                              "-map", "0:v?", "-map", "0:a?", "-f", "null", "-"});
    std::cout << "{\"operation\":\"validate\",\"status\":\""
              << (code == 0 ? "MEDIA_VALID" : "MEDIA_INVALID") << "\",\"exit_code\":" << code << "}\n";
    return code == 0 ? 0 : 1;
}

int proxy(const std::map<std::string, std::string>& options) {
    const std::string ffmpeg = need(options, "--ffmpeg");
    const fs::path input = fs::u8path(need(options, "--input"));
    const fs::path output = fs::u8path(need(options, "--output"));
    if (!fs::is_regular_file(input)) throw std::runtime_error("Input file does not exist.");
    if (fs::absolute(input) == fs::absolute(output)) throw std::runtime_error("Proxy must not overwrite source.");
    if (output.extension() != ".mp4" && output.extension() != ".MP4") throw std::runtime_error("Proxy output must be MP4.");
    const int width = number(options, "--width", 960, 320, 1920);
    const int height = number(options, "--height", 540, 240, 1080);
    if ((width % 2) != 0 || (height % 2) != 0) throw std::runtime_error("Proxy dimensions must be even.");
    if (!output.parent_path().empty()) fs::create_directories(output.parent_path());
    const std::string filter = "scale=" + std::to_string(width) + ":" + std::to_string(height) +
        ":force_original_aspect_ratio=decrease,pad=" + std::to_string(width) + ":" +
        std::to_string(height) + ":(ow-iw)/2:(oh-ih)/2,format=yuv420p";
    const int code = execute({ffmpeg, "-hide_banner", "-y", "-i", input.string(),
        "-vf", filter, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
        "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", output.string()});
    if (code != 0) {
        std::error_code ignored;
        fs::remove(output, ignored);
        std::cout << "{\"operation\":\"proxy\",\"status\":\"PROXY_FAILED\",\"exit_code\":" << code << "}\n";
        return 1;
    }
    std::cout << "{\"operation\":\"proxy\",\"status\":\"PROXY_CREATED\",\"exit_code\":0,\"output\":"
              << json_quote(output.string()) << "}\n";
    return 0;
}

int run_cli(const int argc, char** argv) {
    try {
        if (argc == 2 && std::string(argv[1]) == "--version") {
            std::cout << "{\"name\":\"vactior-media-worker\",\"version\":\"0.1.0\",\"standard\":\"C++20\"}\n";
            return 0;
        }
        if (argc == 2 && std::string(argv[1]) == "--help") {
            std::cout << "Vactior C++20 media worker\nvalidate --ffmpeg PATH --input FILE\nproxy --ffmpeg PATH --input FILE --output FILE [--width N] [--height N]\n";
            return 0;
        }
        if (argc < 2) throw std::runtime_error("Command required; use --help.");
        const std::string command = argv[1];
        const auto options = parse_options(argc, argv, 2);
        if (command == "validate") return validate(options);
        if (command == "proxy") return proxy(options);
        throw std::runtime_error("Unsupported operation: " + command);
    } catch (const std::exception& error) {
        std::cerr << "vactior-media-worker: " << error.what() << '\n';
        std::cout << "{\"status\":\"INVALID_ARGUMENT\",\"error\":" << json_quote(error.what()) << "}\n";
        return 2;
    }
}

} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
    std::vector<std::string> converted;
    converted.reserve(static_cast<std::size_t>(argc));
    for (int i = 0; i < argc; ++i) {
        const int needed = WideCharToMultiByte(CP_UTF8, 0, argv[i], -1, nullptr, 0, nullptr, nullptr);
        if (needed <= 0) return 2;
        std::string value(static_cast<std::size_t>(needed - 1), '\0');
        WideCharToMultiByte(CP_UTF8, 0, argv[i], -1, value.data(), needed, nullptr, nullptr);
        converted.push_back(std::move(value));
    }
    std::vector<char*> args;
    for (auto& value : converted) args.push_back(value.data());
    return run_cli(argc, args.data());
}
#else
int main(int argc, char** argv) {
    return run_cli(argc, argv);
}
#endif
