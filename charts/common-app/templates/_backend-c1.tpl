{{- define "common-app.c1.validate" -}}
{{- $h := .Values.backendRouterHarness -}}
{{- if or $h.storageEnabled $h.enabled $h.armed -}}
{{- if or (ne .Release.Name "backend") (ne .Release.Namespace "labbit") (ne (int .Values.replicaCount) 1) -}}
{{- fail "C1 requires backend in labbit with replicaCount=1" -}}
{{- end -}}
{{- if and $h.enabled (not $h.storageEnabled) -}}
{{- fail "C1 mount requires retained ledger storage" -}}
{{- end -}}
{{- if and $h.armed (not $h.enabled) -}}
{{- fail "C1 arming requires the prepared image/mount profile" -}}
{{- end -}}
{{- if and $h.enabled (not (regexMatch "^c1-lbt167-[a-f0-9]+@sha256:[a-f0-9]{64}$" .Values.image.tag)) -}}
{{- fail "C1 requires a dedicated digest-pinned test image" -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{- define "common-app.c1.env" -}}
{{- if .Values.backendRouterHarness.enabled }}
- name: LABBIT_C1_DIRECTORY
  value: /var/lib/labbit/c1
- name: LABBIT_C1_POD_UID
  valueFrom:
    fieldRef:
      fieldPath: metadata.uid
{{- if .Values.backendRouterHarness.armed }}
- name: LABBIT_C1_HARNESS
  value: WAIT_FOR_OPERATOR
{{- end }}
{{- end }}
{{- end -}}

{{- define "common-app.c1.init" -}}
{{- if .Values.backendRouterHarness.enabled }}
initContainers:
  - name: c1-ledger-permissions
    image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"
    command: ["/bin/sh", "-ec"]
    args:
      - |
        umask 077
        if [ ! -e /ledger/c1 ] && [ ! -L /ledger/c1 ]; then
          mkdir -m 0700 /ledger/c1
        fi
        test -d /ledger/c1 && test ! -L /ledger/c1
        test "$(stat -c '%u:%a' /ledger/c1)" = "100:700"
    securityContext:
      runAsUser: 100
      runAsNonRoot: true
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities:
        drop: ["ALL"]
      seccompProfile:
        type: RuntimeDefault
    resources:
      requests: {cpu: 10m, memory: 16Mi}
      limits: {memory: 32Mi}
    volumeMounts:
      - name: c1-ledger
        mountPath: /ledger
{{- end }}
{{- end -}}
