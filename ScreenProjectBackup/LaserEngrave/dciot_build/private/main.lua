------------------------------------
-- ��ʾ
-- ���ʹ������Lua�༭���߱༭���ĵ����뽫VisualTFT����д򿪵Ĵ��ļ��༭��������ͼ�رգ�
-- ��ΪVisualTFT�����Զ����湦�ܣ���������޸�ʱ����ͬ����VisualTFT���༭��ͼ��
-- VisualTFT��ʱ����ʱ����������޸ĵ����ݽ����ָ���
--
-- Attention
-- If you use other Lua Editor to edit this file, please close the file editor view 
-- opened in the VisualTFT, Because VisualTFT has an automatic save function, 
-- other Lua Editor cannot be synchronized to the VisualTFT edit view when it is modified.
-- When VisualTFT saves regularly, the content modified by other Lua Editor will be restored.
------------------------------------
-- �����г��˳��õĻص�����
-- ���๦�����Ķ�<<LUA�ű�API.pdf>>

-- ҳ�涨����� ��ʼ
local systemInfoSetPage = 2
local mainPage = 21
local reciveTimeDebugText = 5
local debugInfoText = 6
-- ҳ�涨����� ����

-- ��ҳ�涨����� ��ʼ
local startButtonId = 7
local resetButtonId = 2
local shutdownButtonId = 3
local ipStringTextId = 20
local netWorkStateIconId = 8
-- ��ҳ�涨����� ����

-- �����������ڱ��� ��ʼ
local backLightFlashAddr = 1
local backLightVaule = {95}
local backLightProgressId = 2
local backlightTextId = 5
-- �����������ڱ��� ����

-- ��ʼ������
function on_init()
    start_timer(0, 200, 1, 1); -- 200ms��ʱ���ӳ٣��ӳٳ�ʼ���������⡣ֱ�Ӳ���������Ч����ѯ����ʼ���֧�֣�
    set_visiable(mainPage,reciveTimeDebugText,0); -- ��ʼ�����õ����ı����ɼ�
    set_visiable(mainPage,debugInfoText,0); -- ��ʼ�����õ����ı����ɼ�
end

-- ��ʱ�ص�������ϵͳÿ��1�����Զ����á�
function on_systick()
end

-- ��ʱ����ʱ�ص������������õĶ�ʱ����ʱʱ��ִ�д˻ص���������timer_idΪ��Ӧ�Ķ�ʱ��ID
function on_timer(timer_id)
    if timer_id == 0 then
        backLightVaule = read_flash(backLightFlashAddr, 1)
        if tonumber(backLightVaule[0]) <= 10 then -- ��С����ֵ�޶�
            set_backlight(10)
            set_value(systemInfoSetPage, backLightProgressId, 10)
            set_value(systemInfoSetPage, backlightTextId, 10)
        else
            set_backlight(tonumber(backLightVaule[0]))
            set_value(systemInfoSetPage, backLightProgressId, tonumber(backLightVaule[0]))
            set_value(systemInfoSetPage, backlightTextId, tonumber(backLightVaule[0]))
        end
    end
end

-- �û�ͨ�������޸Ŀؼ���ִ�д˻ص�������

function on_control_notify(screen, control, value)

    if screen == systemInfoSetPage then -- �������
        if control == backLightProgressId then
            backLightVaule[0] = value
            set_backlight(value)
            set_value(systemInfoSetPage, backlightTextId, tonumber(backLightVaule[0]))
            write_flash(backLightFlashAddr, backLightVaule)
        end
    end

    if screen == mainPage then
        if control == startButtonId then
            set_value(mainPage, netWorkStateIconId, 0)
            set_text(mainPage, ipStringTextId, "")
        end
        if control == resetButtonId then
            set_value(mainPage, netWorkStateIconId, 0)
            set_text(mainPage, ipStringTextId, "")
        end
    end
end

-- �������л�ʱ��ִ�д˻ص�������screenΪĿ�껭�档
-- function on_screen_change(screen)
-- end
