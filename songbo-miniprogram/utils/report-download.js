const api = require('./api');

function download(record) {
  return new Promise((resolve, reject) => {
    wx.showLoading({ title: '正在生成报告' });
    wx.request({
      url: `${api.baseUrl()}/api/reports/pdf`, method: 'POST', data: record,
      responseType: 'arraybuffer', header: { 'content-type': 'application/json' }, timeout: 30000,
      success(response) {
        if (response.statusCode !== 200) { reject(new Error('报告生成失败')); return; }
        const filePath = `${wx.env.USER_DATA_PATH}/songbo-report-${Date.now()}.pdf`;
        wx.getFileSystemManager().writeFile({ filePath, data: response.data,
          success() { wx.openDocument({ filePath, fileType: 'pdf', showMenu: true,
            success: () => resolve(filePath), fail: error => reject(new Error(error.errMsg || '报告打开失败')) }); },
          fail: error => reject(new Error(error.errMsg || '报告保存失败')) });
      }, fail: error => reject(new Error(error.errMsg || '无法连接报告服务'))
    });
  }).finally(() => wx.hideLoading());
}

module.exports = { download };
