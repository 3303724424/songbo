const api = require('./api')

function createError(message, extra) {
  const error = new Error(message)
  if (extra) Object.assign(error, extra)
  return error
}

function isPdfBytes(data) {
  try {
    let bytes
    if (typeof ArrayBuffer !== 'undefined' && data instanceof ArrayBuffer) {
      bytes = new Uint8Array(data)
    } else if (typeof ArrayBuffer !== 'undefined' && ArrayBuffer.isView(data)) {
      bytes = new Uint8Array(data.buffer, data.byteOffset, data.byteLength)
    } else {
      return false
    }
    if (bytes.byteLength < 5) return false
    return bytes[0] === 0x25 &&
      bytes[1] === 0x50 &&
      bytes[2] === 0x44 &&
      bytes[3] === 0x46 &&
      bytes[4] === 0x2D
  } catch (error) {
    return false
  }
}

function hideLoading() {
  try {
    if (typeof wx !== 'undefined' && wx && typeof wx.hideLoading === 'function') {
      wx.hideLoading()
    }
  } catch (error) {
    // 忽略隐藏加载提示时的环境异常
  }
}

function download(record) {
  if (!record || typeof record !== 'object' || Array.isArray(record)) {
    return Promise.reject(createError('报告数据不正确', { code: 'INVALID_RECORD' }))
  }

  return new Promise((resolve, reject) => {
    let settled = false
    let needHide = false

    function finish(error, filePath) {
      if (settled) return
      settled = true
      if (needHide) {
        needHide = false
        hideLoading()
      }
      if (error) reject(error)
      else resolve(filePath)
    }

    try {
      if (typeof wx === 'undefined' || !wx) {
        finish(createError('无法连接报告服务，请确认后端已启动', { code: 'WX_UNAVAILABLE' }))
        return
      }

      needHide = true
      if (typeof wx.showLoading === 'function') {
        wx.showLoading({ title: '正在生成报告', mask: true })
      }

      if (typeof wx.request !== 'function') {
        finish(createError('无法连接报告服务，请确认后端已启动', { code: 'REQUEST_UNAVAILABLE' }))
        return
      }

      const url = `${api.baseUrl()}/api/reports/pdf`
      wx.request({
        url,
        method: 'POST',
        data: record,
        responseType: 'arraybuffer',
        header: { 'content-type': 'application/json' },
        timeout: 30000,
        success(response) {
          try {
            const res = response || {}
            const statusCode = res.statusCode

            if (statusCode !== 200) {
              if (statusCode === 413) {
                finish(createError('报告数据过大，暂时无法生成报告', {
                  statusCode,
                  code: 'REPORT_TOO_LARGE'
                }))
              } else if (statusCode === 422) {
                finish(createError('报告曲线数据不正确，暂时无法生成报告', {
                  statusCode,
                  code: 'REPORT_INVALID_CURVE'
                }))
              } else if (statusCode === 503) {
                finish(createError('报告服务暂不可用，请稍后再试', {
                  statusCode,
                  code: 'REPORT_UNAVAILABLE'
                }))
              } else {
                finish(createError(`报告生成失败（HTTP ${statusCode}）`, {
                  statusCode,
                  code: 'REPORT_HTTP_ERROR'
                }))
              }
              return
            }

            if (!isPdfBytes(res.data)) {
              finish(createError('报告服务返回的文件不是有效 PDF', {
                statusCode,
                code: 'INVALID_PDF'
              }))
              return
            }

            let userDataPath = ''
            let fs = null
            try {
              userDataPath = wx.env && wx.env.USER_DATA_PATH
              fs = typeof wx.getFileSystemManager === 'function' ? wx.getFileSystemManager() : null
            } catch (error) {
              fs = null
            }

            if (!userDataPath || typeof userDataPath !== 'string' || !fs || typeof fs.writeFile !== 'function') {
              finish(createError('无法访问本机存储，请稍后重试', { code: 'STORAGE_UNAVAILABLE' }))
              return
            }

            const filePath = `${userDataPath}/songbo-report-${Date.now()}.pdf`

            try {
              fs.writeFile({
                filePath,
                data: res.data,
                success() {
                  if (typeof wx.openDocument !== 'function') {
                    finish(createError('当前微信环境不支持打开 PDF', {
                      code: 'OPEN_DOCUMENT_UNAVAILABLE',
                      filePath
                    }))
                    return
                  }
                  try {
                    wx.openDocument({
                      filePath,
                      fileType: 'pdf',
                      showMenu: true,
                      success() {
                        finish(null, filePath)
                      },
                      fail(error) {
                        finish(createError('报告已保存，但无法打开预览', {
                          code: 'OPEN_FAILED',
                          filePath,
                          cause: error && error.errMsg
                        }))
                      }
                    })
                  } catch (error) {
                    finish(createError('报告已保存，但无法打开预览', {
                      code: 'OPEN_FAILED',
                      filePath,
                      cause: error && error.message
                    }))
                  }
                },
                fail(error) {
                  finish(createError('报告保存失败，请检查存储空间', {
                    code: 'WRITE_FAILED',
                    filePath,
                    cause: error && error.errMsg
                  }))
                }
              })
            } catch (error) {
              finish(createError('报告保存失败，请检查存储空间', {
                code: 'WRITE_FAILED',
                filePath,
                cause: error && error.message
              }))
            }
          } catch (error) {
            finish(error instanceof Error ? error : createError(String(error)))
          }
        },
        fail(error) {
          finish(createError('无法连接报告服务，请确认后端已启动', {
            code: 'REQUEST_FAILED',
            cause: error && (error.errMsg || error.message)
          }))
        }
      })
    } catch (error) {
      finish(error instanceof Error ? error : createError(String(error)))
    }
  })
}

module.exports = { download, isPdfBytes }
