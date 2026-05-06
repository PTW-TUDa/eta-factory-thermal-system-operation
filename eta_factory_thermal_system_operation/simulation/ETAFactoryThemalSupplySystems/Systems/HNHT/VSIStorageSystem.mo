within ETAFactoryThemalSupplySystems.Systems.HNHT;
model VSIStorageSystem
  extends ThermalSystemsControlLib.BaseClasses.AutomationBaseClasses.SystemContinuous_Storage(systemFlowControl(nComponents=2));
  extends ThermalSystemsControlLib.BaseClasses.FluidBaseClasses.FluidFourPort_CounterFlow;
  extends ThermalSystemsControlLib.BaseClasses.Icons.LayeredStorage_Icon;
  parameter Modelica.Units.SI.Temperature T_start_lower=313.15   "Start value for lower temperature";
  parameter Modelica.Units.SI.Temperature T_start_mid=318.15   "Start value for mid temperature";
  parameter Modelica.Units.SI.Temperature T_start_upper=323.15   "Start value for upper temperature";

  ThermalSystemsControlLib.Components.LayeredStorage.LayeredHeatingStorage
                                                                  VSIStorage(
    redeclare package Medium = Medium,
    V=7,
    n_Seg_per_Valve=n_Seg_per_Valve,
    n_Valve=n_Valve,
    T_start_mid=T_start_mid,
    T_start_lower=T_start_lower,
    T_start_upper=T_start_upper)
                     annotation (Placement(transformation(extent={{80,10},{100,-10}})));
  ThermalSystemsControlLib.Components.Pumps.Pump PU306(redeclare package Medium = Medium,
                                                       pumpType=11) annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=180,
        origin={70,90})));
  ThermalSystemsControlLib.Components.Valves.ThreeWayValve SV305(redeclare package Medium = Medium,
                                                                 redeclare ETAFactoryThemalSupplySystems.Records.SV deviceData(m_flow_nominal=3, riseTime=60))
                  annotation (Placement(transformation(extent={{80,-70},{100,-50}})));
  ThermalSystemsControlLib.Components.Pumps.Pump PU305(pumpType=11) annotation (Placement(transformation(extent={{80,-100},{100,-80}})));
  ThermalSystemsControlLib.Components.Valves.ThreeWayValve SV306(redeclare package Medium = Medium,
                                                                 redeclare ETAFactoryThemalSupplySystems.Records.SV deviceData(
      dp_nominal(displayUnit="bar"),
      m_flow_nominal=3,
      riseTime=60))                                                                                                             annotation (Placement(transformation(extent={{80,70},{100,50}})));
  ThermalSystemsControlLib.Components.Valves.TwoWayValve SV307(
    redeclare package Medium = Medium,
    k=5,
    yMin=0.25,
    redeclare ETAFactoryThemalSupplySystems.Records.RV deviceData(m_flow_nominal=3, riseTime=60))                                    annotation (Placement(transformation(extent={{80,-36},{100,-16}})));
  ThermalSystemsControlLib.Components.HeatMeter.HeatMeter WMZ305(redeclare package Medium = Medium)
                                                                 annotation (Placement(transformation(extent={{80,20},{100,40}})));
  Modelica.Blocks.Sources.IntegerExpression ControlMode0(y=0) annotation (Placement(transformation(extent={{-24,-100},{-4,-80}})));
  Modelica.Blocks.Logical.Not not1 annotation (Placement(transformation(extent={{40,40},{60,60}})));
  Modelica.Blocks.Sources.RealExpression realExpression(y=100)
                                                             annotation (Placement(transformation(extent={{20,60},{40,80}})));
  Modelica.Fluid.Sensors.Temperature temperature1(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{100,-20},{120,0}})));
  Modelica.Blocks.Logical.And and1 annotation (Placement(transformation(extent={{-20,8},{0,28}})));
  Modelica.Blocks.Logical.And and2 annotation (Placement(transformation(extent={{20,100},{40,120}})));
  ThermalSystemsControlLib.Components.BufferStorage.Interfaces.BufferStorageState localStorageState annotation (Placement(transformation(extent={{-10,-120},{10,-100}})));
  Modelica.Blocks.Logical.Or or1 annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=180,
        origin={30,150})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe2(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    length=2,
    diameter=0.05,
    n_Bending=2)  annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=180,
        origin={164,22})));
  Modelica.Fluid.Sensors.Temperature temperature2(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{120,8},{140,-12}})));
  Modelica.Blocks.Logical.GreaterThreshold greaterThreshold_SV306(threshold=99) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=180,
        origin={34,224})));
  Modelica.Blocks.Interfaces.RealInput fTemperatureBufferStorageSetPoint annotation (Placement(transformation(extent={{-140,-120},{-100,-80}})));
  Modelica.Blocks.Interfaces.RealInput fTemperatureBufferStorage annotation (Placement(transformation(extent={{-140,-160},{-100,-120}})));
  Modelica.Blocks.Sources.IntegerExpression ControlMode1(y=1) annotation (Placement(transformation(extent={{-66,-44},{-46,-24}})));
  Modelica.Blocks.Sources.IntegerExpression ControlMode2(y=2) annotation (Placement(transformation(extent={{-66,-28},{-46,-8}})));
  ThermalSystemsControlLib.BaseClasses.Utilities.IntegerSwitch integerSwitch annotation (Placement(transformation(extent={{-36,-36},{-16,-16}})));
  Modelica.Blocks.Logical.LogicalSwitch logicalSwitch annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=270,
        origin={-30,174})));
  Modelica.Blocks.Logical.And and_charge annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=180,
        origin={-4,266})));
  Modelica.Blocks.Logical.And and_discharge annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=180,
        origin={-4,216})));
  Modelica.Blocks.Logical.LessThreshold lessThreshold_SV305(threshold=1) annotation (Placement(transformation(extent={{44,178},{24,198}})));
  Modelica.Blocks.Logical.LessThreshold lessThreshold_SV306(threshold=1) annotation (Placement(transformation(extent={{42,256},{22,276}})));
  Modelica.Blocks.Logical.GreaterThreshold greaterThreshold_SV305(threshold=99) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=180,
        origin={32,304})));
  parameter Boolean use_PressureLoss=true "= true to consider pressure loss";
  replaceable package Medium = Modelica.Media.Water.ConstantPropertyLiquidWater annotation (choicesAllMatching=true);
  parameter Integer n_Seg_per_Valve=3 "Number of volume segments per feeding valve";
  parameter Integer n_Valve=7 "Number of feeding valves";
  Modelica.Blocks.Interfaces.RealInput T_ambient annotation (Placement(transformation(extent={{-140,120},{-100,160}})));
  Modelica.Blocks.Math.Max max1 annotation (Placement(transformation(extent={{-172,-6},{-152,14}})));
equation
  connect(PU305.port_a, port_a2) annotation (Line(points={{100,-100},{100,-100}}, color={0,127,255}));
  connect(port_a1,PU306. port_a) annotation (Line(points={{60,100},{80,100}}, color={0,127,255}));
  connect(PU306.port_b,SV306. port_a) annotation (Line(points={{80,80},{90,80},{90,70},{100,70}}, color={0,127,255}));
  connect(SV305.port_a, PU305.port_b) annotation (Line(points={{100,-70},{100,-80}}, color={0,127,255}));
  connect(SV306.port_a1, port_b2) annotation (Line(points={{100,60},{120,60},{120,100},{100,100}}, color={0,127,255}));
  connect(SV307.port_a, SV305.port_b) annotation (Line(points={{100,-36},{100,-50}}, color={0,127,255}));
  connect(VSIStorage.port_b, SV307.port_b) annotation (Line(points={{100,-10},{100,-16}}, color={0,127,255}));
  connect(SV305.port_a1, port_b1) annotation (Line(points={{100,-60},{120,-60},{120,-120},{60,-120},{60,-100}}, color={0,127,255}));
  connect(SV306.port_b, WMZ305.port_b) annotation (Line(points={{100,50},{100,40},{100,40}}, color={0,127,255}));
  connect(ControlMode0.y, PU305.nControlModeAutomatic) annotation (Line(points={{-3,-90},{40,-90},{40,-95},{78,-95}}, color={255,127,0}));
  connect(SV305.nControlModeAutomatic, ControlMode0.y) annotation (Line(points={{78,-65},{40,-65},{40,-90},{-3,-90}}, color={255,127,0}));
  connect(SV306.nControlModeAutomatic, ControlMode0.y) annotation (Line(points={{78,65},{40,65},{40,-90},{-3,-90}},color={255,127,0}));
  connect(PU306.nControlModeAutomatic, ControlMode0.y) annotation (Line(points={{58,95},{40,95},{40,-90},{-3,-90}},color={255,127,0}));
  connect(not1.y,SV306. bSetStatusOnAutomatic) annotation (Line(points={{61,50},{70,50},{70,51},{78,51}}, color={255,0,255}));
  connect(realExpression.y,SV306. fSetPointAutomatic) annotation (Line(points={{41,70},{44,70},{44,59},{78,59}}, color={0,0,127}));
  connect(PU305.fSetPointAutomatic, PU306.fSetPointAutomatic) annotation (Line(points={{78,-89},{50,-89},{50,90},{58,90},{58,89}}, color={0,0,127}));
  connect(SV305.fSetPointAutomatic, SV306.fSetPointAutomatic) annotation (Line(points={{78,-59},{44,-59},{44,59},{78,59}}, color={0,0,127}));
  connect(temperature1.port, SV307.port_b) annotation (Line(points={{110,-20},{106,-20},{106,-16},{100,-16}},
                                                                                          color={0,127,255}));
  connect(temperature1.T, WMZ305.fFeedTemperature) annotation (Line(points={{117,-10},{120,-10},{120,30},{102,30}}, color={0,0,127}));
  connect(bAlgorithmPermission,PU306. bAlgorithmPermission) annotation (Line(points={{-120,50},{20,50},{20,85},{58,85}}, color={255,0,255}));
  connect(SV306.bAlgorithmPermission,PU306. bAlgorithmPermission) annotation (Line(points={{78,55},{20,55},{20,85},{58,85}}, color={255,0,255}));
  connect(SV307.bAlgorithmPermission,PU306. bAlgorithmPermission) annotation (Line(points={{78,-21},{20,-21},{20,85},{58,85}}, color={255,0,255}));
  connect(SV305.bAlgorithmPermission, PU306.bAlgorithmPermission) annotation (Line(points={{78,-55},{20,-55},{20,85},{58,85}}, color={255,0,255}));
  connect(PU305.bAlgorithmPermission, PU306.bAlgorithmPermission) annotation (Line(points={{78,-85},{20,-85},{20,85},{58,85}}, color={255,0,255}));
  connect(SV306.fTemperatureExternal,PU306. fSetPointAutomatic) annotation (Line(points={{85,72},{84,72},{84,76},{50,76},{50,90},{58,90},{58,89}}, color={0,0,127}));
  connect(SV306.fThermalPowerExternal,PU306. fSetPointAutomatic) annotation (Line(points={{95.2,72},{95.2,76},{50,76},{50,90},{58,90},{58,89}}, color={0,0,127}));
  connect(SV305.fTemperatureExternal, PU306.fSetPointAutomatic) annotation (Line(points={{85,-72},{50,-72},{50,90},{58,90},{58,89}}, color={0,0,127}));
  connect(SV305.fThermalPowerExternal, PU306.fSetPointAutomatic) annotation (Line(points={{95.2,-72},{50,-72},{50,90},{58,90},{58,89}}, color={0,0,127}));
  connect(WMZ305.fHeatFlowRate, SV307.fThermalPowerExternal) annotation (Line(points={{79,30},{74,30},{74,-46},{96,-46},{96,-44},{95,-44},{95,-38}},
                                                                                                                                   color={0,0,127}));
  connect(systemFlowControl.bSetStatusOn_Components[1], SV307.bSetStatusOnAutomatic) annotation (Line(points={{-19,70},{10,70},{10,-17},{78,-17}}, color={255,0,255}));
  connect(and1.u1, systemFlowControl.bSetStatusOn_Components[2]) annotation (Line(points={{-22,18},{-19,18},{-19,70}}, color={255,0,255}));
  connect(and1.y, PU305.bSetStatusOnAutomatic) annotation (Line(points={{1,18},{6,18},{6,-81},{78,-81}}, color={255,0,255}));
  connect(and2.u1, systemFlowControl.bSetStatusOn_Components[2]) annotation (Line(points={{18,110},{8,110},{8,70},{-19,70}}, color={255,0,255}));
  connect(not1.y, and2.u2) annotation (Line(points={{61,50},{60,50},{60,74},{18,74},{18,102}}, color={255,0,255}));
  connect(and2.y,PU306. bSetStatusOnAutomatic) annotation (Line(points={{41,110},{46,110},{46,80},{52,80},{52,81},{58,81}}, color={255,0,255}));
  connect(or1.u1,PU306. bStatusOn) annotation (Line(points={{42,150},{65,150},{65,79}}, color={255,0,255}));
  connect(PU305.bStatusOn, or1.u2) annotation (Line(points={{85,-79},{85,-78},{194,-78},{194,158},{42,158}}, color={255,0,255}));
  connect(PU306.fThermalPowerExternal, WMZ305.fHeatFlowRate) annotation (Line(points={{75,102},{75,92},{79,92},{79,30}}, color={0,0,127}));
  connect(PU305.fThermalPowerExternal, WMZ305.fHeatFlowRate) annotation (Line(points={{95,-102},{95,-100},{79,-100},{79,30}}, color={0,0,127}));
  connect(selectSetPoint.fSetPoint,PU306. fSetPointAutomatic) annotation (Line(points={{-59,30},{50,30},{50,90},{58,90},{58,89}}, color={0,0,127}));
  connect(VSIStorage.port_a, pipe2.port_a) annotation (Line(points={{100,10},{114,10},{114,14},{148,14},{148,12},{154,12}},
                                                                                        color={0,127,255}));
  connect(WMZ305.port_a, pipe2.port_b) annotation (Line(points={{100,20},{148,20},{148,32},{154,32}}, color={0,127,255}));
  connect(not1.u, SV305.bSetStatusOnAutomatic) annotation (Line(points={{38,50},{28,50},{28,-51},{78,-51}}, color={255,0,255}));
  connect(and1.u2, SV305.bSetStatusOnAutomatic) annotation (Line(points={{-22,10},{-22,-51},{78,-51}}, color={255,0,255}));
  connect(VSIStorage.localStorageState, localStorageState) annotation (Line(points={{90,-11},{0,-11},{0,-110}}, color={0,0,0}));
  connect(temperature2.port, pipe2.port_a) annotation (Line(points={{130,8},{130,14},{148,14},{148,12},{154,12}},
                                                                                                 color={0,127,255}));
  connect(PU305.fTemperatureExternal, temperature2.T) annotation (Line(points={{85,-102},{85,-116},{118,-116},{118,-46},{146,-46},{146,-2},{137,-2}}, color={0,0,127}));
  connect(PU306.fTemperatureExternal, temperature1.T) annotation (Line(points={{65,102},{120,102},{120,-10},{117,-10}}, color={0,0,127}));
  connect(selectLocalControlModeBoolean.bLoading, SV305.bSetStatusOnAutomatic) annotation (Line(points={{-59,-70},{-22,-70},{-22,-51},{78,-51}}, color={255,0,255}));
  connect(greaterThreshold_SV306.u, SV306.fOperatingPoint) annotation (Line(points={{46,224},{52,224},{52,244},{176,244},{176,49},{90,49}}, color={0,0,127}));
  connect(or1.y, systemFlowControl.bStatusOn_Components[2]) annotation (Line(points={{19,150},{-30,150},{-30,81}}, color={255,0,255}));
  connect(VSIStorage.mode, selectLocalControlModeBoolean.bLoading) annotation (Line(points={{101.8,0},{-22,0},{-22,-70},{-59,-70}}, color={255,0,255}));
  connect(ControlMode2.y, integerSwitch.u1) annotation (Line(points={{-45,-18},{-38,-18}}, color={255,127,0}));
  connect(ControlMode1.y, integerSwitch.u3) annotation (Line(points={{-45,-34},{-38,-34}}, color={255,127,0}));
  connect(selectLocalControlModeBoolean.bLoading, integerSwitch.u2) annotation (Line(points={{-59,-70},{-22,-70},{-22,-50},{-38,-50},{-38,-26}}, color={255,0,255}));
  connect(SV307.nControlModeAutomatic, integerSwitch.y) annotation (Line(points={{78,-31},{-8,-31},{-8,-26},{-16,-26}}, color={255,127,0}));
  connect(fTemperatureBufferStorageSetPoint, SV307.fSetPointAutomatic) annotation (Line(points={{-120,-100},{36,-100},{36,-25},{78,-25}}, color={0,0,127}));
  connect(SV307.fTemperatureExternal, fTemperatureBufferStorage) annotation (Line(points={{85,-38},{-32,-38},{-32,-140},{-120,-140}}, color={0,0,127}));
  connect(selectLocalControlModeBoolean.bLoading, logicalSwitch.u2) annotation (Line(points={{-59,-70},{-144,-70},{-144,232},{-30,232},{-30,186}}, color={255,0,255}));
  connect(logicalSwitch.y, systemFlowControl.bStatusOn_Components[1]) annotation (Line(points={{-30,163},{-30,81}}, color={255,0,255}));
  connect(SV305.fOperatingPoint, lessThreshold_SV305.u) annotation (Line(points={{90,-49},{90,-50},{202,-50},{202,196},{54,196},{54,188},{46,188}}, color={0,0,127}));
  connect(and_charge.y, logicalSwitch.u1) annotation (Line(points={{-15,266},{-38,266},{-38,186}}, color={255,0,255}));
  connect(and_discharge.y, logicalSwitch.u3) annotation (Line(points={{-15,216},{-22,216},{-22,186}}, color={255,0,255}));
  connect(SV306.fOperatingPoint, lessThreshold_SV306.u) annotation (Line(points={{90,49},{176,49},{176,244},{52,244},{52,266},{44,266}}, color={0,0,127}));
  connect(SV305.fOperatingPoint, greaterThreshold_SV305.u) annotation (Line(points={{90,-49},{90,-50},{202,-50},{202,304},{44,304}}, color={0,0,127}));
  connect(greaterThreshold_SV305.y, and_charge.u2) annotation (Line(points={{21,304},{12,304},{12,274},{8,274}}, color={255,0,255}));
  connect(lessThreshold_SV306.y, and_charge.u1) annotation (Line(points={{21,266},{8,266}}, color={255,0,255}));
  connect(lessThreshold_SV305.y, and_discharge.u1) annotation (Line(points={{23,188},{18,188},{18,216},{8,216}}, color={255,0,255}));
  connect(greaterThreshold_SV306.y, and_discharge.u2) annotation (Line(points={{23,224},{8,224}}, color={255,0,255}));
  connect(selectControlMode.bSetStatusOn, bStatusOn) annotation (Line(points={{-59,70},{-50,70},{-50,110}}, color={255,0,255}));
  connect(VSIStorage.T_ambient, T_ambient) annotation (Line(points={{78,0},{70,0},{70,-54},{-94,-54},{-94,-24},{-120,-24},{-120,140}}, color={0,0,127}));
  connect(max1.y, selectSetPoint.fOperatingPoint) annotation (Line(points={{-151,4},{-70,4},{-70,18}}, color={0,0,127}));
  connect(PU305.fOperatingPoint, max1.u2) annotation (Line(points={{90,-79},{116,-79},{116,-166},{-184,-166},{-184,-2},{-174,-2}}, color={0,0,127}));
  connect(PU306.fOperatingPoint, max1.u1) annotation (Line(points={{70,79},{70,54},{68,54},{68,-40},{-10,-40},{-10,-42},{-40,-42},{-40,-50},{-90,-50},{-90,-20},{-186,-20},{-186,10},{-174,10}}, color={0,0,127}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false, grid={2,2},
        extent={{-100,-120},{100,100}})),                        Diagram(coordinateSystem(preserveAspectRatio=false, grid={2,2},
        extent={{-100,-100},{100,100}})),
    Documentation(info="<html>
<p>Port a2 is the inlet port for &quot;charge&quot;.</p>
<p>Port a1 is the inlet port for &quot;discharge&quot;.</p>
</html>"));
end VSIStorageSystem;
