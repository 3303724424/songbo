Component({
  data:{
    selected:0,
    hidden:false,
    list:[
      {text:'首页',pagePath:'/pages/home/home'},
      {text:'体验',pagePath:'/pages/experience/experience'},
      {text:'记录',pagePath:'/pages/records/records'},
      {text:'我的',pagePath:'/pages/profile/profile'}
    ]
  },
  lifetimes:{attached(){this.syncSelected()}},
  pageLifetimes:{show(){this.syncSelected()}},
  methods:{
    syncSelected(){const pages=getCurrentPages();const route=pages.length?`/${pages[pages.length-1].route}`:'';const selected=this.data.list.findIndex(item=>item.pagePath===route);if(selected>=0)this.setData({selected})},
    switchTab(e){const {path}=e.currentTarget.dataset;wx.switchTab({url:path})}
  }
})
