# Codex 실행 환경 주의사항

- 로컬 PowerShell에서는 Python 3.14.5 사용 가능
- Codex 샌드박스에서는 `AppData\Local\Python\bin` 접근 제한 발생
- Codex 기본 작업은 내장 Python 3.12.14의 절대 경로를 사용한다.
  `C:\Users\acholyte\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe`
- `PATH` 재설정만으로는 해결되지 않을 수 있음
- 실행 전 `-V`로 실제 버전을 확인한다. 개인 개발 Python 3.14.5 호환성 검증은 별도 가상환경에서 수행한다.
- [020 1단계 실행 환경과 재현 절차](docs/020/reports/01-environment.md)를 참고한다. 이후 020 단계별 결과 보고서는 `docs/020/reports/`에서 관리한다.
