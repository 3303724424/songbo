const app=getApp();
const api=require('../../utils/api');
Page({
  data:{heartRate:false,consent:false,dataMode:'simulated_device',connecting:false},
  onShow(){wx.hideTabBar();const d=app.globalData.devices||{};this.setData({heartRate:!!d.heartRate,dataMode:d.dataMode||'simulated_device'});if(d.heartRate&&d.dataMode==='real_device')this.connectReal()},
  toggleConsent(){this.setData({consent:!this.data.consent})},
  connect(){if(this.data.connecting)return;wx.showActionSheet({itemList:['连接真实手环','使用模拟手环演示'],success:({tapIndex})=>{if(tapIndex===0)this.connectReal();else {this.setData({heartRate:true,dataMode:'simulated_device'});wx.showToast({title:'已选择模拟手环',icon:'success'})}}})},
  async connectReal(){
    if(this.data.connecting)return;
    this.setData({connecting:true});
    try{const status=await api.request('/api/devices/ppg');
      if(!status.connected)throw new Error(status.message);
      this.setData({heartRate:true,dataMode:'real_device'});
      app.globalData.devices={heartRate:true,dataMode:'real_device'};
      if(!status.signalUsable)wx.showModal({title:'手环已连接',content:status.message,showCancel:false});
      else wx.showToast({title:'真实手环已连接',icon:'success'});
    }catch(error){this.setData({heartRate:false,dataMode:'real_device'});app.globalData.devices={heartRate:false,dataMode:'real_device'};wx.showModal({title:'手环数据未接入',content:error.message||'请检查硬件连接',showCancel:false})}
    finally{this.setData({connecting:false})}
  },
  continueExperience(){if(this.data.heartRate&&!this.data.consent){wx.showToast({title:'请先确认数据用途',icon:'none'});return}if(this.data.heartRate){this.next();return}this.manual()},
  next(){app.globalData.devices={heartRate:true,dataMode:this.data.dataMode};wx.navigateTo({url:'/pages/plan/plan'})},
  manual(){app.globalData.devices={heartRate:false};wx.navigateTo({url:'/pages/plan/plan'})}
})
